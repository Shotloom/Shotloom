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

from shotloom_types.io import load_project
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
    return out
