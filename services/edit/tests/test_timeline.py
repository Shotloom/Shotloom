"""Test edit engine: artefatti sintetici, niente media reali."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import opentimelineio as otio
from shotloom_edit.profiles import PROFILES
from shotloom_edit.timeline import build_timeline, build_timelines
from shotloom_types.project import Project
from shotloom_types.shot_scores import CameraScores, ScoreBucket, ShotScores
from shotloom_types.sync import Method, SyncResult
from shotloom_types.timeline import Role, Timeline

YOUTUBE = PROFILES["youtube"]
TIKTOK = PROFILES["tiktok"]


def _scores(recs: list[str]) -> ShotScores:
    buckets = []
    for i, rec in enumerate(recs):
        per_cam = {
            cid: CameraScores(
                speech=1.0 if rec == cid else 0.0,
                sharpness=0.8,
                exposure=0.8,
            )
            for cid in ("cam_a", "cam_b")
        }
        buckets.append(
            ScoreBucket(index=i, start_ms=i * 1000, scores=per_cam, recommended_camera_id=rec)
        )
    return ShotScores(
        schema_version="1.0",
        bucket_ms=1000,
        camera_ids=["cam_a", "cam_b"],
        buckets=buckets,
    )


def _project() -> Project:
    return Project.model_validate(
        {
            "schema_version": "1.0",
            "id": str(uuid.uuid4()),
            "name": "t",
            "created_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
            "cameras": [
                {"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"},
                {"id": "cam_b", "label": "B", "path": "raw/b.mp4", "role": "additional"},
            ],
            "settings": {"language": "it", "target_platforms": ["youtube"]},
        }
    )


def _sync(offset_b: int = -412) -> SyncResult:
    return SyncResult(
        schema_version="1.0",
        ref_camera_id="cam_a",
        offsets_ms={"cam_a": 0, "cam_b": offset_b},
        confidence={"cam_b": 0.95},
        method=Method.audio_xcorr,
    )


def _program(timeline: Timeline) -> object:
    return next(t for t in timeline.tracks if t.role == Role.program)


def test_two_segments_with_sync_offset() -> None:
    scores = _scores(["cam_b"] * 5 + ["cam_a"] * 5)
    tl = build_timeline(_project(), _sync(), scores, YOUTUBE)
    clips = _program(tl).clips  # type: ignore[union-attr]
    assert len(clips) == 2
    first, second = clips
    # cam_b offset -412 → t_cam = t_ref + 412
    assert (first.src_in_ms, first.src_out_ms) == (412, 5412)
    assert (second.camera_id, second.src_in_ms, second.src_out_ms) == ("cam_a", 5000, 10000)
    # contiguità timeline
    assert (first.timeline_in_ms, first.timeline_out_ms) == (0, 5000)
    assert (second.timeline_in_ms, second.timeline_out_ms) == (5000, 10000)
    assert first.meta and first.meta.reason and "speech" in first.meta.reason
    roles = {(t.id, t.role) for t in tl.tracks}
    assert ("ref_cam_a", Role.camera_reference) in roles
    assert ("ref_cam_b", Role.camera_reference) in roles
    assert ("audio_mix", Role.mix) in roles


def test_isolated_bucket_does_not_cut() -> None:
    recs = ["cam_a"] * 3 + ["cam_b"] + ["cam_a"] * 6
    tl = build_timeline(_project(), _sync(), _scores(recs), YOUTUBE)
    assert len(_program(tl).clips) == 1  # type: ignore[union-attr]


def test_fallback_ref_when_cam_not_started() -> None:
    # cam_b inizia 3s dopo la ref: a t=1000 il suo src sarebbe negativo → fallback ref
    recs = ["cam_a"] + ["cam_b"] * 9
    tl = build_timeline(_project(), _sync(offset_b=3000), _scores(recs), YOUTUBE)
    clips = _program(tl).clips  # type: ignore[union-attr]
    assert len(clips) == 2
    assert clips[1].camera_id == "cam_a"
    assert (clips[1].src_in_ms, clips[1].src_out_ms) == (1000, 10000)
    assert clips[1].meta and "non attiva" in (clips[1].meta.reason or "")


def test_hook_skips_weak_intro() -> None:
    recs = ["cam_a"] * 4 + ["cam_b"] * 6
    scores = _scores(recs)
    for bucket in scores.buckets[:4]:  # intro debole: composite ~0.05
        for s in bucket.scores.values():
            s.speech, s.sharpness, s.exposure = 0.0, 0.1, 0.1
    tl = build_timeline(_project(), _sync(0), scores, TIKTOK)
    first = _program(tl).clips[0]  # type: ignore[union-attr]
    assert first.timeline_in_ms == 0
    assert first.src_in_ms == 4000  # intro saltato
    # stesso input su YouTube (niente hook): si parte da 0
    tl_yt = build_timeline(_project(), _sync(0), scores, YOUTUBE)
    assert _program(tl_yt).clips[0].src_in_ms == 0  # type: ignore[union-attr]


def test_build_timelines_writes_files(tmp_path: Path) -> None:
    (tmp_path / "analysis").mkdir()
    (tmp_path / "project.json").write_text(_project().model_dump_json(), encoding="utf-8")
    (tmp_path / "analysis" / "sync.json").write_text(_sync().model_dump_json(), encoding="utf-8")
    (tmp_path / "analysis" / "shot_scores.json").write_text(
        _scores(["cam_b"] * 5 + ["cam_a"] * 5).model_dump_json(), encoding="utf-8"
    )

    out = build_timelines(tmp_path, ["youtube"])
    assert "youtube" in out

    saved = Timeline.model_validate(
        json.loads((tmp_path / "timeline" / "edit_youtube.json").read_text(encoding="utf-8"))
    )
    assert len(_program(saved).clips) == 2  # type: ignore[union-attr]

    otio_tl = otio.adapters.read_from_file(str(tmp_path / "timeline" / "edit_youtube.otio"))
    assert len(otio_tl.tracks) == 1
    assert len(otio_tl.tracks[0]) == 2
