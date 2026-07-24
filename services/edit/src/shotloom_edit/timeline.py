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
from pathlib import Path

from shotloom_types.io import atomic_write_json, load_project
from shotloom_types.project import Project
from shotloom_types.shot_scores import CameraScores, ScoreBucket, ShotScores
from shotloom_types.sync import SyncResult
from shotloom_types.timeline import Clip, Kind, Meta, Platform, Role, Timeline, Track

from .otio_writer import write_otio
from .profiles import PROFILES, PlatformProfile

HOOK_MAX_SKIP_MS = 5000
HOOK_MIN_COMPOSITE = 0.3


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


def _segments(
    buckets: list[ScoreBucket], profile: PlatformProfile, bucket_ms: int, start_idx: int
) -> list[tuple[int, int, str]]:
    """Segmenti (t0_ms, t1_ms, cam_id) su confini di bucket."""
    min_hold = max(1, profile.min_hold_ms // bucket_ms)
    first = buckets[start_idx]
    current = first.recommended_camera_id or sorted(first.scores)[0]
    segments: list[tuple[int, int, str]] = []
    cuts: list[int] = []
    seg_start = start_idx
    for i in range(start_idx + 1, len(buckets)):
        candidate = buckets[i].recommended_camera_id
        if not candidate or candidate == current:
            continue
        hold_ok = all(
            buckets[j].recommended_camera_id == candidate
            for j in range(i, min(i + min_hold, len(buckets)))
        )
        recent = sum(1 for c in cuts if i - c < 60_000 // bucket_ms)
        if hold_ok and recent < profile.max_cuts_per_min:
            segments.append((seg_start * bucket_ms, i * bucket_ms, current))
            cuts.append(i)
            current = candidate
            seg_start = i
    segments.append((seg_start * bucket_ms, len(buckets) * bucket_ms, current))
    return segments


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


def build_timeline(
    project: Project, sync: SyncResult, scores: ShotScores, profile: PlatformProfile
) -> Timeline:
    bucket_ms = scores.bucket_ms
    buckets = scores.buckets
    if not buckets:
        raise ValueError("shot_scores senza bucket")
    ref_id = sync.ref_camera_id
    offsets = sync.offsets_ms
    start_idx = _hook_start(buckets, profile, bucket_ms)

    program_clips: list[Clip] = []
    ref_clips: dict[str, list[Clip]] = {c.id: [] for c in project.cameras}
    cursor = 0
    for t0, t1, cam_id in _segments(buckets, profile, bucket_ms, start_idx):
        src_in = t0 - offsets.get(cam_id, 0)
        reason = _reason(buckets[t0 // bucket_ms], cam_id)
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
    tracks.append(
        Track(
            id="audio_mix",
            kind=Kind.audio,
            role=Role.mix,
            clips=[
                Clip(
                    camera_id=ref_id,
                    src_in_ms=0,
                    src_out_ms=cursor,
                    timeline_in_ms=0,
                    timeline_out_ms=cursor,
                    meta=None,
                )
            ],
        )
    )
    return Timeline(schema_version="1.0", platform=Platform(profile.platform), tracks=tracks)


def build_timelines(
    project_dir: Path | str, platforms: list[str] | None = None
) -> dict[str, Timeline]:
    """Costruisce e scrive timeline/edit_<platform>.json (+ .otio) per ogni piattaforma."""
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

    out_dir = project_dir / "timeline"
    out_dir.mkdir(parents=True, exist_ok=True)
    media_paths = {c.id: c.path for c in project.cameras}
    result: dict[str, Timeline] = {}
    for name in names:
        timeline = build_timeline(project, sync, scores, PROFILES[name])
        atomic_write_json(
            out_dir / f"edit_{name}.json",
            timeline.model_dump(mode="json", exclude_none=True),
        )
        write_otio(out_dir / f"edit_{name}.otio", timeline, media_paths)
        result[name] = timeline
    return result
