"""Sottotitoli (#3): SRT nella lingua scelta, con traduzione locale opzionale.

Se la lingua sottotitoli coincide con quella del parlato (o non e' impostata) si
riusa la trascrizione cosi' com'e'. Se differisce, si traduce a blocchi con un LLM
locale (lo stesso modello delle caption, extra `llm`, iniettabile -> i test girano
con un modello finto), preservando numero, ordine e tempi dei segmenti.

Output: analysis/subtitles.srt, consumato dall'export (sidecar o burn-in).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from shotloom_types.io import atomic_write_json, load_project, ref_camera
from shotloom_types.timeline import Clip, Kind, Role, Timeline, Track
from shotloom_types.transcript import Segment, Transcript

from .caption import CaptionModel, default_caption_model

BATCH = 40  # segmenti per prompt: contesto LLM contenuto e resa allineata
# righe numerate `N. testo` (separatore richiesto: se manca la riga viene ignorata
# e il segmento tiene il testo originale -> mai testo corrotto, al piu' non tradotto)
_LINE_RE = re.compile(r"^\s*(\d+)\s*[.):\t\-]\s*(.*\S)?\s*$")

_LANG_NAMES = {
    "it": "italiano",
    "en": "English",
    "es": "espanol",
    "fr": "francais",
    "de": "Deutsch",
    "pt": "portugues",
}


def _ts(ms: int) -> str:
    """Millisecondi -> timestamp SRT `HH:MM:SS,mmm`."""
    if ms < 0:
        ms = 0
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, milli = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{milli:03d}"


def segments_to_srt(segments: list[Segment]) -> str:
    """Blocchi SRT separati da riga vuota; file termina con singolo newline."""
    blocks = [
        f"{i}\n{_ts(seg.start_ms)} --> {_ts(seg.end_ms)}\n{seg.text}"
        for i, seg in enumerate(segments, start=1)
    ]
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def _lang_name(code: str) -> str:
    return _LANG_NAMES.get(code.lower(), code)


def build_translate_prompt(texts: list[str], target: str, source: str) -> str:
    """Prompt di traduzione a righe numerate. Puro: testabile senza modello."""
    lines = "\n".join(f"{i}. {t}" for i, t in enumerate(texts, start=1))
    return (
        f"Traduci dal {_lang_name(source)} al {_lang_name(target)} ogni riga numerata.\n"
        "Regole: mantieni ESATTAMENTE la stessa numerazione, una riga di output per "
        "numero, traduci solo il testo, non unire ne' aggiungere righe, niente commenti.\n\n"
        f"{lines}\n"
    )


def parse_translation(response: str, count: int) -> dict[int, str]:
    """Estrae {numero: testo} dalle righe `N. ...` della risposta del modello."""
    out: dict[int, str] = {}
    for line in response.splitlines():
        m = _LINE_RE.match(line)
        if not m:
            continue
        n = int(m.group(1))
        text = (m.group(2) or "").strip()
        if 1 <= n <= count and text:
            out[n] = text
    return out


def translate_segments(
    segments: list[Segment],
    *,
    target_language: str,
    source_language: str,
    model: CaptionModel,
) -> list[Segment]:
    """Traduce il testo dei segmenti preservando id/tempi. A blocchi di BATCH.

    Se una riga tradotta manca, tiene il testo originale di quel segmento.
    """
    result: list[Segment] = []
    for start in range(0, len(segments), BATCH):
        batch = segments[start : start + BATCH]
        texts = [seg.text.replace("\n", " ").strip() for seg in batch]
        parsed = parse_translation(
            model.complete(build_translate_prompt(texts, target_language, source_language)),
            len(batch),
        )
        for i, seg in enumerate(batch, start=1):
            result.append(seg.model_copy(update={"text": parsed.get(i, seg.text)}))
    return result


def build_subtitles(
    project_dir: Path | str,
    *,
    target_language: str | None = None,
    model: CaptionModel | None = None,
) -> Path:
    """Scrive analysis/subtitles.srt nella lingua scelta. Ritorna il path.

    Nessuna traduzione (nessun modello richiesto) se il target coincide col parlato.
    """
    project_dir = Path(project_dir)
    project = load_project(project_dir)
    transcript_path = project_dir / "analysis" / "transcript.json"
    if not transcript_path.is_file():
        raise FileNotFoundError(
            f"serve la trascrizione prima dei sottotitoli: {transcript_path} (lancia l'ASR)"
        )
    transcript = Transcript.model_validate(json.loads(transcript_path.read_text(encoding="utf-8")))
    source = transcript.language
    target = target_language or project.settings.subtitle_language or source

    segments = transcript.segments
    if target.lower() != source.lower():
        segments = translate_segments(
            segments,
            target_language=target,
            source_language=source,
            model=model or default_caption_model(),
        )

    out = project_dir / "analysis" / "subtitles.srt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(segments_to_srt(segments), encoding="utf-8")
    # scrivi i sottotitoli anche NELLA timeline (#45 WYSIWYG): così OpenCut li rende in
    # anteprima e l'export li brucia dalla stessa fonte → preview == export, editabili.
    annotate_subtitles(project_dir)
    return out


# --- sottotitoli nella timeline (#45 WYSIWYG) -------------------------------------
# L'SRT è in tempo sorgente (ref); il montaggio taglia/riordina → va rimappato sul
# tempo timeline, per piattaforma. La traccia risultante (role=subtitles) è la fonte
# unica: preview (TextTrack OpenCut) ed export (burn) leggono da lì.


def _srt_ms(ts: str) -> int:
    h, m, rest = ts.strip().split(":")
    s, milli = rest.split(",")
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(milli)


def parse_srt(text: str) -> list[tuple[int, int, str]]:
    """Blocchi SRT → (start_ms, end_ms, testo). Tollerante a numerazione/spazi."""
    blocks: list[tuple[int, int, str]] = []
    for raw in text.strip().split("\n\n"):
        lines = raw.splitlines()
        ti = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if ti is None:
            continue
        a, b = lines[ti].split("-->")
        body = "\n".join(lines[ti + 1 :]).strip()
        if body:
            blocks.append((_srt_ms(a), _srt_ms(b), body))
    return blocks


def remap_to_timeline(
    blocks: list[tuple[int, int, str]], ref_clips: list[tuple[int, int, int, int]]
) -> list[tuple[int, int, str]]:
    """Proietta i sottotitoli (tempo ref) sul tempo timeline (#30).

    `ref_clips`: (src_in, src_out, tl_in, tl_out) della traccia ref. Fuori dalle finestre
    tenute il sottotitolo sparisce (teaser); a cavallo di più finestre viene emesso una
    volta per finestra, coi tempi compattati come la timeline.
    """
    out: list[tuple[int, int, str]] = []
    for s, e, body in blocks:
        for si, so, ti, _to in ref_clips:
            os_, oe = max(s, si), min(e, so)
            if os_ < oe:
                out.append((ti + (os_ - si), ti + (oe - si), body))
    out.sort()
    return out


def annotate_subtitles(project_dir: Path | str, platforms: list[str] | None = None) -> None:
    """Scrive la traccia `subtitles` (testo rimappato al montaggio) in ogni timeline.

    Idempotente: rimpiazza una traccia sottotitoli esistente. No-op se manca l'SRT.
    """
    project_dir = Path(project_dir)
    project = load_project(project_dir)
    analysis = project_dir / "analysis"
    src = next(
        (analysis / n for n in ("subtitles.srt", "transcript.srt") if (analysis / n).is_file()),
        None,
    )
    if src is None:
        return
    blocks = parse_srt(src.read_text(encoding="utf-8"))
    if not blocks:
        return
    ref_id = ref_camera(project).id
    names = platforms or [p.value for p in project.settings.target_platforms]
    tl_dir = project_dir / "timeline"
    for name in names:
        path = tl_dir / f"edit_{name}.json"
        if not path.is_file():
            continue
        timeline = Timeline.model_validate(json.loads(path.read_text(encoding="utf-8")))
        ref_track = next(
            (
                t
                for t in timeline.tracks
                if t.role == Role.camera_reference and t.camera_id == ref_id and t.clips
            ),
            None,
        )
        if ref_track is not None:
            ref_clips = sorted(
                (c.src_in_ms, c.src_out_ms, c.timeline_in_ms, c.timeline_out_ms)
                for c in ref_track.clips
            )
            remapped = remap_to_timeline(blocks, ref_clips)
        else:
            remapped = list(blocks)  # nessuna traccia ref: tempi sorgente
        # sostituisci la traccia sottotitoli (mai duplicare)
        timeline.tracks = [t for t in timeline.tracks if t.role != Role.subtitles]
        sub_clips = [
            Clip(
                camera_id=ref_id,
                src_in_ms=ti,
                src_out_ms=to,
                timeline_in_ms=ti,
                timeline_out_ms=to,
                text=body,
            )
            for ti, to, body in remapped
        ]
        if sub_clips:
            timeline.tracks.append(
                Track(id="subtitles", kind=Kind.subtitle, role=Role.subtitles, clips=sub_clips)
            )
        atomic_write_json(path, timeline.model_dump(mode="json", exclude_none=True))
