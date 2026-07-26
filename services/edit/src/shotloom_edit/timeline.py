"""Motore di rough cut (Fase 5): regole + profili → timeline JSON + OTIO.

Legge gli artefatti di analysis (sync.json, shot_scores.json) e produce
timeline/edit_<platform>.json (+ .otio per debug/interchange).

Convenzione sync (PLAN 8.2): t_ref = t_cam + offset_ms → src cam = t_ref - offset.
Regole v1: tagli su confini di bucket; hold minimo per piattaforma; tetto
tagli/min; hook shorts; fallback ref se la cam non era attiva. Ogni clip AI
porta `reason` ispezionabile (NFR7).
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from shotloom_types.io import atomic_write_json, load_project
from shotloom_types.project import EditRhythm, Project
from shotloom_types.shot_scores import CameraScores, ScoreBucket, ShotScores
from shotloom_types.sync import SyncResult
from shotloom_types.timeline import Clip, Crop, Kind, Meta, Platform, Role, Timeline, Track

from .otio_writer import write_otio
from .profiles import PROFILES, PlatformProfile

HOOK_MAX_SKIP_MS = 5000
HOOK_MIN_COMPOSITE = 0.3
SPEECH_ACTIVE = 0.3  # soglia energia VAD per considerare uno speaker "attivo" (#4)

# preset ritmo (#4): (moltiplicatore hold, moltiplicatore densità tagli) sul profilo
_RHYTHM_PRESETS: dict[str, tuple[float, float]] = {
    "calm": (1.6, 0.6),
    "balanced": (1.0, 1.0),
    "punchy": (0.6, 1.6),
    "platform_default": (1.0, 1.0),
}


def _effective_profile(profile: PlatformProfile, rhythm: EditRhythm | None) -> PlatformProfile:
    """Applica preset ritmo + override numerici al profilo piattaforma (#4).

    Nessun rhythm (o platform_default senza override) → profilo invariato: lo strategy
    `score` resta identico ad oggi.
    """
    if rhythm is None:
        return profile
    preset = rhythm.preset.value if rhythm.preset else "platform_default"
    hold_mult, cuts_mult = _RHYTHM_PRESETS.get(preset, (1.0, 1.0))
    return replace(
        profile,
        min_hold_ms=rhythm.min_hold_ms or round(profile.min_hold_ms * hold_mult),
        max_hold_ms=rhythm.max_hold_ms or round(profile.max_hold_ms * hold_mult),
        max_cuts_per_min=rhythm.max_cuts_per_min
        or max(1, round(profile.max_cuts_per_min * cuts_mult)),
    )


def _speech(bucket: ScoreBucket, cam: str | None) -> float:
    if not cam:
        return 0.0
    s = bucket.scores.get(cam)
    return (s.speech or 0.0) if s else 0.0


def _cam_by_role(roles: dict[str, str | None], role: str) -> str | None:
    return next((cid for cid, r in roles.items() if r == role), None)


def _resolve_speaker_layout(
    rhythm: EditRhythm | None, roles: dict[str, str | None]
) -> tuple[str, str, str, str | None] | None:
    """(layout, cam_a, cam_b, cam_wide|None) per lo speaker_follow, o None se i ruoli
    non bastano (→ fallback allo strategy `score`)."""
    a = _cam_by_role(roles, "speaker_a")
    b = _cam_by_role(roles, "speaker_b")
    w = _cam_by_role(roles, "wide")
    layout = rhythm.cam_layout.value if rhythm and rhythm.cam_layout else "auto"
    if layout == "auto":
        if a and b and w:
            layout = "two_close_plus_wide"
        elif a and b:
            layout = "two_close"
        else:
            return None
    if layout == "two_close_plus_wide" and a and b and w:
        return (layout, a, b, w)
    if layout == "two_close" and a and b:
        return (layout, a, b, None)
    return None


def _desired_cam(
    bucket: ScoreBucket, a_cam: str, b_cam: str, wide_cam: str | None, layout: str
) -> str:
    """Cam ideale per un bucket: close di chi parla; wide su overlap/silenzio (3-cam)."""
    a, b = _speech(bucket, a_cam), _speech(bucket, b_cam)
    if layout == "two_close_plus_wide" and wide_cam:
        both = a >= SPEECH_ACTIVE and b >= SPEECH_ACTIVE
        neither = a < SPEECH_ACTIVE and b < SPEECH_ACTIVE
        if both or neither:
            return wide_cam
    return a_cam if a >= b else b_cam


def _speaker_segments(
    buckets: list[ScoreBucket],
    profile: PlatformProfile,
    bucket_ms: int,
    start_idx: int,
    a_cam: str,
    b_cam: str,
    wide_cam: str | None,
    layout: str,
) -> list[tuple[int, int, str]]:
    """Segmenti (t0,t1,cam) che seguono il parlante (#4), con hysteresis anti-flicker
    e cutaway di varietà sulla wide (non sull'altro close)."""
    min_hold = max(1, profile.min_hold_ms // bucket_ms)
    max_hold = max(min_hold, profile.max_hold_ms // bucket_ms)
    max_cuts = profile.max_cuts_per_min
    desired = [_desired_cam(b, a_cam, b_cam, wide_cam, layout) for b in buckets]
    segments: list[tuple[int, int, str]] = []
    cuts: list[int] = []
    seg_start = start_idx
    current = desired[start_idx]
    for i in range(start_idx + 1, len(buckets)):
        recent = sum(1 for c in cuts if i - c < 60_000 // bucket_ms)
        want = desired[i]
        if want != current and i - seg_start >= min_hold and recent < max_cuts:
            # hysteresis: il nuovo target deve reggere min_hold prima di tagliare
            hold_ok = all(desired[j] == want for j in range(i, min(i + min_hold, len(buckets))))
            if hold_ok:
                segments.append((seg_start * bucket_ms, i * bucket_ms, current))
                cuts.append(i)
                seg_start, current = i, want
                continue
        if i - seg_start >= max_hold and recent < max_cuts and wide_cam and current != wide_cam:
            segments.append((seg_start * bucket_ms, i * bucket_ms, current))
            cuts.append(i)
            seg_start, current = i, wide_cam
    segments.append((seg_start * bucket_ms, len(buckets) * bucket_ms, current))
    return segments


def _speaker_reason(
    bucket: ScoreBucket, cam: str, a_cam: str, b_cam: str, wide_cam: str | None
) -> str:
    """reason ispezionabile per lo speaker_follow (#4)."""
    if cam == wide_cam:
        a, b = _speech(bucket, a_cam), _speech(bucket, b_cam)
        both = a >= SPEECH_ACTIVE and b >= SPEECH_ACTIVE
        neither = a < SPEECH_ACTIVE and b < SPEECH_ACTIVE
        tag = "wide_overlap" if both else "wide_silence" if neither else "wide_variety"
        return f"speaker_follow: {tag}"
    return f"speaker_follow: {cam} (energy {_speech(bucket, cam):.2f})"


def _composite(scores: CameraScores) -> float:
    """Stessi pesi di analysis.scoring.composite (duplicato: edit non dipende da analysis)."""
    return (
        0.5 * (scores.speech or 0.0)
        + 0.3 * (scores.sharpness or 0.0)
        + 0.2 * (scores.exposure or 0.0)
    )


def _hook_start(buckets: list[ScoreBucket], profile: PlatformProfile, bucket_ms: int) -> int:
    """Primo bucket 'forte' (solo profili hook): salta l'intro debole."""
    if not profile.hook:
        return 0
    max_skip = HOOK_MAX_SKIP_MS // bucket_ms
    for i, bucket in enumerate(buckets[: max_skip + 1]):
        best = max((_composite(s) for s in bucket.scores.values()), default=0.0)
        if best >= HOOK_MIN_COMPOSITE:
            return i
    return 0


def _best_alt(bucket: ScoreBucket, current: str, offsets: dict[str, int], t0_ms: int) -> str | None:
    """Migliore camera diversa da `current` e già attiva a t0 (per lo stacco di varietà)."""
    best: tuple[float, str] | None = None
    for cam_id, scores in sorted(bucket.scores.items()):
        if cam_id == current or t0_ms - offsets.get(cam_id, 0) < 0:
            continue
        value = _composite(scores)
        if best is None or value > best[0]:
            best = (value, cam_id)
    return best[1] if best else None


def _segments(
    buckets: list[ScoreBucket],
    profile: PlatformProfile,
    bucket_ms: int,
    start_idx: int,
    offsets: dict[str, int],
) -> list[tuple[int, int, str]]:
    """Segmenti (t0_ms, t1_ms, cam_id) su confini di bucket.

    Due meccanismi: (1) taglio naturale quando un'altra cam è raccomandata e tiene per
    min_hold; (2) stacco di varietà quando la stessa cam resta oltre max_hold (evita
    un montaggio a inquadratura unica su un talking-head), lungo almeno min_hold.
    """
    min_hold = max(1, profile.min_hold_ms // bucket_ms)
    max_hold = max(min_hold, profile.max_hold_ms // bucket_ms)
    max_cuts = profile.max_cuts_per_min
    first = buckets[start_idx]
    current = first.recommended_camera_id or sorted(first.scores)[0]
    segments: list[tuple[int, int, str]] = []
    cuts: list[int] = []
    seg_start = start_idx
    forced_until = -1  # dopo uno stacco di varietà, niente cut naturale per min_hold
    for i in range(start_idx + 1, len(buckets)):
        recent = sum(1 for c in cuts if i - c < 60_000 // bucket_ms)
        candidate = buckets[i].recommended_camera_id
        if candidate and candidate != current and i >= forced_until:
            hold_ok = all(
                buckets[j].recommended_camera_id == candidate
                for j in range(i, min(i + min_hold, len(buckets)))
            )
            if hold_ok and recent < max_cuts:
                segments.append((seg_start * bucket_ms, i * bucket_ms, current))
                cuts.append(i)
                current, seg_start = candidate, i
                continue
        if i - seg_start >= max_hold and recent < max_cuts:
            alt = _best_alt(buckets[i], current, offsets, i * bucket_ms)
            if alt is not None:
                segments.append((seg_start * bucket_ms, i * bucket_ms, current))
                cuts.append(i)
                current, seg_start = alt, i
                forced_until = i + min_hold
    segments.append((seg_start * bucket_ms, len(buckets) * bucket_ms, current))
    return segments


def _segment_score(buckets: list[ScoreBucket], bucket_ms: int, t0: int, t1: int) -> float:
    """Forza media di un segmento: composite (speech/qualità) sui suoi bucket."""
    i0 = t0 // bucket_ms
    i1 = max(i0 + 1, t1 // bucket_ms)
    vals = [
        max((_composite(s) for s in buckets[i].scores.values()), default=0.0)
        for i in range(i0, min(i1, len(buckets)))
    ]
    return sum(vals) / len(vals) if vals else 0.0


def _select_teaser(
    segments: list[tuple[int, int, str]],
    buckets: list[ScoreBucket],
    bucket_ms: int,
    target_ms: int,
) -> tuple[list[tuple[int, int, str]], bool]:
    """Sottoinsieme di segmenti entro `target_ms` (#30): hook + i più forti, in ordine.

    Ritorna (segmenti, is_teaser). Se il montaggio è già ≤ target (o target non valido)
    ritorna i segmenti invariati con is_teaser=False. L'ultimo aggiunto (il meno forte)
    viene rifilato per centrare il target; ordine finale cronologico.
    """
    total = sum(t1 - t0 for t0, t1, _ in segments)
    if target_ms <= 0 or total <= target_ms or len(segments) <= 1:
        return segments, False
    rest = sorted(
        range(1, len(segments)),
        key=lambda i: _segment_score(buckets, bucket_ms, segments[i][0], segments[i][1]),
        reverse=True,
    )
    chosen: list[int] = []
    acc = 0
    for i in [0, *rest]:  # il primo segmento (hook) è sempre incluso
        if acc >= target_ms:
            break
        chosen.append(i)
        acc += segments[i][1] - segments[i][0]
    segs = list(segments)
    over = acc - target_ms
    if over > 0:
        t0, t1, cam = segs[chosen[-1]]
        segs[chosen[-1]] = (t0, max(t0 + bucket_ms, t1 - over), cam)
    return [segs[i] for i in sorted(chosen)], True


# --- single-cam: viewport virtuali (wide/close) da un solo master (#18) ---
CLOSE_ZOOM_MIN, CLOSE_ZOOM_MAX = 0.4, 0.8
FaceBoxes = dict[int, tuple[float, float, float, float]]


def _close_crop(box: tuple[float, float, float, float]) -> Crop:
    """Rect di 'close' attorno al volto (aspect del full frame preservato)."""
    cx, cy, _fw, fh = box
    z = min(CLOSE_ZOOM_MAX, max(CLOSE_ZOOM_MIN, fh * 3.5))
    x = min(1 - z, max(0.0, cx - z / 2))
    y = min(1 - z, max(0.0, cy - z / 2))
    return Crop(x=round(x, 4), y=round(y, 4), w=round(z, 4), h=round(z, 4))


def _median_face_box(
    face_boxes: FaceBoxes, i: int, j: int
) -> tuple[float, float, float, float] | None:
    present = [face_boxes[k] for k in range(i, j) if k in face_boxes]
    if not present:
        return None
    present.sort(key=lambda b: b[0])  # per cx
    return present[len(present) // 2]


def _single_cam_segments(
    buckets: list[ScoreBucket], profile: PlatformProfile, bucket_ms: int, face_boxes: FaceBoxes
) -> list[tuple[int, int, Crop | None, str]]:
    """Rough cut da un solo video: alterna wide (full) e close (sul volto), mai zoom
    cieco — il close esiste solo se c'è un volto rilevato in quel blocco (#18)."""
    max_hold = max(1, profile.max_hold_ms // bucket_ms)
    total = len(buckets)
    raw: list[tuple[int, int, Crop | None, str]] = []
    i = idx = 0
    while i < total:
        j = min(i + max_hold, total)
        if idx % 2 == 0:  # parte wide: stabilisce la scena, poi alterna
            raw.append((i, j, None, "single: wide"))
        else:
            box = _median_face_box(face_boxes, i, j)
            if box is not None:
                raw.append((i, j, _close_crop(box), "single: close (volto)"))
            else:
                raw.append((i, j, None, "single: wide (nessun volto)"))
        i, idx = j, idx + 1
    # unisci wide adiacenti (es. close→wide per volto mancante): niente tagli a vuoto
    merged: list[tuple[int, int, Crop | None, str]] = []
    for seg in raw:
        if merged and merged[-1][2] is None and seg[2] is None:
            s = merged[-1]
            merged[-1] = (s[0], seg[1], None, s[3])
        else:
            merged.append(seg)
    return [(t0 * bucket_ms, t1 * bucket_ms, crop, reason) for t0, t1, crop, reason in merged]


def _reason(bucket: ScoreBucket, cam_id: str) -> str:
    s = bucket.scores.get(cam_id)
    if s is None:
        return f"→ {cam_id}"
    parts = []
    if s.speech is not None:
        parts.append(f"speech {s.speech:.2f}")
    if s.sharpness is not None:
        parts.append(f"sharp {s.sharpness:.2f}")
    if s.exposure is not None:
        parts.append(f"expo {s.exposure:.2f}")
    return f"→ {cam_id}: " + ", ".join(parts)


# --- lock utente: i clip bloccati sopravvivono alla rigenerazione AI (PLAN §12) ---
# Semantica: il segmento bloccato resta fisso al suo posto sulla timeline; l'AI
# rigenera tutto il resto attorno, senza ripple. In ogni clip di questo engine
# durata src e durata timeline coincidono, quindi ritagliare è lineare.


def _reclip(clip: Clip, new_t0: int, new_t1: int) -> Clip:
    """Nuovo clip ristretto a [new_t0, new_t1) sulla timeline, sorgente riallineata."""
    delta = new_t0 - clip.timeline_in_ms
    return Clip(
        camera_id=clip.camera_id,
        src_in_ms=clip.src_in_ms + delta,
        src_out_ms=clip.src_in_ms + delta + (new_t1 - new_t0),
        timeline_in_ms=new_t0,
        timeline_out_ms=new_t1,
        meta=clip.meta,
    )


def _subtract(clip: Clip, lt0: int, lt1: int) -> list[Clip]:
    """Rimuove da `clip` la parte che cade in [lt0, lt1). Ritorna 0..2 pezzi."""
    t0, t1 = clip.timeline_in_ms, clip.timeline_out_ms
    if lt1 <= t0 or lt0 >= t1:  # nessuna sovrapposizione
        return [clip]
    pieces: list[Clip] = []
    if t0 < lt0:
        pieces.append(_reclip(clip, t0, lt0))
    if t1 > lt1:
        pieces.append(_reclip(clip, lt1, t1))
    return pieces


def _apply_locks(fresh: list[Clip], locked: list[Clip]) -> list[Clip]:
    """Reinserisce i clip bloccati nel programma rigenerato, ritagliando i clip AI
    che li coprono. Risultato ordinato e contiguo (i clip AI tassellano [0, durata))."""
    if not locked:
        return fresh
    intervals = sorted((c.timeline_in_ms, c.timeline_out_ms) for c in locked)
    result: list[Clip] = []
    for clip in fresh:
        pieces = [clip]
        for lt0, lt1 in intervals:
            pieces = [p for piece in pieces for p in _subtract(piece, lt0, lt1)]
        result.extend(pieces)
    result.extend(locked)
    result.sort(key=lambda c: c.timeline_in_ms)
    return result


def _locked_program_clips(path: Path) -> list[Clip]:
    """Clip del programma con user_locked=True nella timeline esistente (se c'è)."""
    if not path.is_file():
        return []
    try:
        tl = Timeline.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, OSError):
        return []
    program = next((t for t in tl.tracks if t.role == Role.program), None)
    if program is None:
        return []
    return [c for c in program.clips if c.meta and c.meta.user_locked]


def _build_mix(
    program_clips: list[Clip],
    ref_id: str,
    audio_start: int,
    cursor: int,
    offsets: dict[str, int],
    audio_mode: str,
    best_cam: str | None,
    teaser: bool = False,
) -> list[Clip]:
    """Traccia audio secondo la modalità (#2).

    - follow_video: un clip per segmento program, dalla cam visibile (segue il video)
    - best_mic: una traccia continua dalla cam col mic migliore
    - ref (default): una traccia continua dalla cam di riferimento

    In un teaser (#30) i segmenti non sono contigui nel tempo sorgente: anche ref e
    best_mic vanno tagliati per segmento (l'audio continuo non combacerebbe coi salti).
    """
    if audio_mode == "follow_video":
        return [
            Clip(
                camera_id=c.camera_id,
                src_in_ms=c.src_in_ms,
                src_out_ms=c.src_out_ms,
                timeline_in_ms=c.timeline_in_ms,
                timeline_out_ms=c.timeline_out_ms,
                meta=None,
            )
            for c in program_clips
        ]
    cam = best_cam if (audio_mode == "best_mic" and best_cam) else ref_id
    if teaser:
        clips: list[Clip] = []
        for c in program_clips:
            t0_ref = c.src_in_ms + offsets.get(c.camera_id, 0)  # cam-time → ref-time
            src = max(0, t0_ref - offsets.get(cam, 0))  # ref-time → cam scelta
            dur = c.timeline_out_ms - c.timeline_in_ms
            clips.append(
                Clip(
                    camera_id=cam,
                    src_in_ms=src,
                    src_out_ms=src + dur,
                    timeline_in_ms=c.timeline_in_ms,
                    timeline_out_ms=c.timeline_out_ms,
                    meta=None,
                )
            )
        return clips
    src_in = max(0, audio_start - offsets.get(cam, 0))  # ref-time → cam-time
    return [
        Clip(
            camera_id=cam,
            src_in_ms=src_in,
            src_out_ms=src_in + cursor,
            timeline_in_ms=0,
            timeline_out_ms=cursor,
            meta=None,
        )
    ]


def _build_single_cam(
    project: Project,
    profile: PlatformProfile,
    buckets: list[ScoreBucket],
    bucket_ms: int,
    offsets: dict[str, int],
    face_boxes: FaceBoxes,
    locked_clips: list[Clip] | None,
    audio_mode: str,
) -> Timeline:
    """Timeline da un solo master: program con viewport (crop) su una traccia continua."""
    cam = project.cameras[0]
    program_clips = [
        Clip(
            camera_id=cam.id,
            src_in_ms=t0,
            src_out_ms=t1,
            timeline_in_ms=t0,
            timeline_out_ms=t1,
            meta=Meta(ai_generated=True, user_locked=False, reason=reason, crop=crop),
        )
        for t0, t1, crop, reason in _single_cam_segments(buckets, profile, bucket_ms, face_boxes)
    ]
    program_clips = _apply_locks(program_clips, locked_clips or [])
    total = program_clips[-1].timeline_out_ms if program_clips else 0
    ref_clip = Clip(
        camera_id=cam.id, src_in_ms=0, src_out_ms=total, timeline_in_ms=0, timeline_out_ms=total
    )
    mix = _build_mix(program_clips, cam.id, 0, total, offsets, audio_mode, None, teaser=False)
    tracks = [
        Track(id="program", kind=Kind.video, role=Role.program, clips=program_clips),
        Track(
            id=f"ref_{cam.id}",
            kind=Kind.video,
            role=Role.camera_reference,
            camera_id=cam.id,
            clips=[ref_clip],
        ),
        Track(id="audio_mix", kind=Kind.audio, role=Role.mix, clips=mix),
    ]
    return Timeline(schema_version="1.0", platform=Platform(profile.platform), tracks=tracks)


def build_timeline(
    project: Project,
    sync: SyncResult,
    scores: ShotScores,
    profile: PlatformProfile,
    locked_clips: list[Clip] | None = None,
    audio_mode: str = "ref",
    best_cam: str | None = None,
    duration_mode: str = "full",
    duration_target_ms: int | None = None,
    rhythm: EditRhythm | None = None,
    roles: dict[str, str | None] | None = None,
    face_boxes: FaceBoxes | None = None,
) -> Timeline:
    bucket_ms = scores.bucket_ms
    buckets = scores.buckets
    if not buckets:
        raise ValueError("shot_scores senza bucket")
    ref_id = sync.ref_camera_id
    offsets = sync.offsets_ms
    profile = _effective_profile(profile, rhythm)  # preset ritmo + override (#4)

    # single-cam (#18): un solo master → viewport virtuali (wide/close) invece di
    # cambi camera. Stesso editor/timeline/export, multicam invariato.
    if len(project.cameras) == 1:
        return _build_single_cam(
            project,
            profile,
            buckets,
            bucket_ms,
            offsets,
            face_boxes or {},
            locked_clips,
            audio_mode,
        )

    start_idx = _hook_start(buckets, profile, bucket_ms)

    # strategia di montaggio (#4): speaker_follow se i ruoli lo permettono, altrimenti score
    strategy = rhythm.strategy.value if rhythm and rhythm.strategy else "score"
    speaker = _resolve_speaker_layout(rhythm, roles or {}) if strategy == "speaker_follow" else None
    if speaker is not None:
        s_layout, a_cam, b_cam, wide_cam = speaker
        segments = _speaker_segments(
            buckets, profile, bucket_ms, start_idx, a_cam, b_cam, wide_cam, s_layout
        )
    else:
        segments = list(_segments(buckets, profile, bucket_ms, start_idx, offsets))

    # teaser/anteprima per piattaforma (#30): riduci a un sottoinsieme entro il target
    teaser = False
    if duration_mode in ("target", "highlight") and duration_target_ms:
        segments, teaser = _select_teaser(segments, buckets, bucket_ms, duration_target_ms)

    program_clips: list[Clip] = []
    ref_clips: dict[str, list[Clip]] = {c.id: [] for c in project.cameras}
    cursor = 0
    for t0, t1, cam_id in segments:
        src_in = t0 - offsets.get(cam_id, 0)
        bucket = buckets[t0 // bucket_ms]
        if speaker is not None:
            reason = _speaker_reason(bucket, cam_id, speaker[1], speaker[2], speaker[3])
        else:
            reason = _reason(bucket, cam_id)
        if teaser:
            reason = f"teaser {_segment_score(buckets, bucket_ms, t0, t1):.2f} · {reason}"
        if src_in < 0:
            # la cam scelta non era ancora attiva: fallback ref per questo segmento
            reason = f"cam non attiva a t={t0} ms → ref ({reason})"
            cam_id, src_in = ref_id, t0
        dur = t1 - t0
        program_clips.append(
            Clip(
                camera_id=cam_id,
                src_in_ms=src_in,
                src_out_ms=src_in + dur,
                timeline_in_ms=cursor,
                timeline_out_ms=cursor + dur,
                meta=Meta(ai_generated=True, user_locked=False, reason=reason),
            )
        )
        for cid, clips in ref_clips.items():
            rin = t0 - offsets.get(cid, 0)
            if rin >= 0:
                clips.append(
                    Clip(
                        camera_id=cid,
                        src_in_ms=rin,
                        src_out_ms=rin + dur,
                        timeline_in_ms=cursor,
                        timeline_out_ms=cursor + dur,
                        meta=None,
                    )
                )
        cursor += dur

    program_clips = _apply_locks(program_clips, locked_clips or [])
    tracks = [Track(id="program", kind=Kind.video, role=Role.program, clips=program_clips)]
    tracks += [
        Track(
            id=f"ref_{cid}",
            kind=Kind.video,
            role=Role.camera_reference,
            camera_id=cid,
            clips=clips,
        )
        for cid, clips in ref_clips.items()
    ]
    # audio: se l'hook ha saltato l'intro (start_idx > 0) parte dallo stesso istante
    # ref del video, non da 0 (A/V sync). La sorgente dipende da audio_mode (#2).
    audio_start = start_idx * bucket_ms
    mix_clips = _build_mix(
        program_clips, ref_id, audio_start, cursor, offsets, audio_mode, best_cam, teaser
    )
    tracks.append(Track(id="audio_mix", kind=Kind.audio, role=Role.mix, clips=mix_clips))
    return Timeline(schema_version="1.0", platform=Platform(profile.platform), tracks=tracks)


def build_timelines(
    project_dir: Path | str,
    platforms: list[str] | None = None,
    *,
    reset: bool = False,
    audio_mode: str | None = None,
) -> dict[str, Timeline]:
    """Costruisce e scrive timeline/edit_<platform>.json (+ .otio) per ogni piattaforma.

    `reset=True`: rigenera da zero ignorando i clip bloccati (#25); default: li preserva.
    `audio_mode`: override (ref | best_mic | follow_video); se None usa settings (#2).
    """
    project_dir = Path(project_dir)
    project = load_project(project_dir)
    analysis = project_dir / "analysis"
    sync = SyncResult.model_validate(
        json.loads((analysis / "sync.json").read_text(encoding="utf-8"))
    )
    scores = ShotScores.model_validate(
        json.loads((analysis / "shot_scores.json").read_text(encoding="utf-8"))
    )
    names = platforms or [p.value for p in project.settings.target_platforms]

    # sorgente audio del montaggio (#2): override del chiamante, poi settings, poi ref
    settings_mode = getattr(project.settings, "audio_mode", None)
    mode = audio_mode or (settings_mode.value if settings_mode else None) or "ref"
    best_cam: str | None = None
    if mode == "best_mic":
        audio_scores = analysis / "audio_scores.json"
        if audio_scores.is_file():
            best_cam = json.loads(audio_scores.read_text(encoding="utf-8")).get("best_camera_id")

    # durata/teaser per piattaforma (#30): full | target (target_ms) | highlight
    durations = getattr(project.settings, "durations", None) or {}
    # ritmo + ruoli camera (#4): stessi per tutte le piattaforme
    rhythm = getattr(project.settings, "edit_rhythm", None)
    roles = {
        c.id: (str(c.edit_role) if getattr(c, "edit_role", None) else None) for c in project.cameras
    }

    # single-cam (#18): traccia del volto per i viewport (se calcolata dallo scoring)
    face_boxes: FaceBoxes | None = None
    faces_path = analysis / "faces.json"
    if len(project.cameras) == 1 and faces_path.is_file():
        data = json.loads(faces_path.read_text(encoding="utf-8"))
        face_boxes = {int(k): tuple(v) for k, v in data.get("boxes", {}).items()}  # type: ignore[misc]

    out_dir = project_dir / "timeline"
    out_dir.mkdir(parents=True, exist_ok=True)
    media_paths = {c.id: c.path for c in project.cameras}
    result: dict[str, Timeline] = {}
    for name in names:
        # preserva i clip che l'utente ha bloccato nella timeline precedente (PLAN §12),
        # a meno di un reset esplicito (#25)
        locked = [] if reset else _locked_program_clips(out_dir / f"edit_{name}.json")
        dur = durations.get(name)
        d_mode = str(dur.mode) if dur and dur.mode else "full"  # Mode (StrEnum) o str
        d_target = dur.target_ms if dur else None
        timeline = build_timeline(
            project,
            sync,
            scores,
            PROFILES[name],
            locked_clips=locked,
            audio_mode=mode,
            best_cam=best_cam,
            duration_mode=d_mode,
            duration_target_ms=d_target,
            rhythm=rhythm,
            roles=roles,
            face_boxes=face_boxes,
        )
        atomic_write_json(
            out_dir / f"edit_{name}.json",
            timeline.model_dump(mode="json", exclude_none=True),
        )
        write_otio(out_dir / f"edit_{name}.otio", timeline, media_paths)
        result[name] = timeline
    return result
