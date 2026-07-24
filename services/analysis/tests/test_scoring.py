"""Test scoring: metriche sintetiche, niente ffmpeg né VAD reale (iniettati)."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import numpy as np
from shotloom_analysis.scoring import (
    composite,
    exposure_score,
    motion_score,
    normalize,
    recommend,
    score_project,
    sharpness_score,
    speech_fractions,
)
from shotloom_types.shot_scores import CameraScores, ShotScores


def _scores(**kwargs: float) -> CameraScores:
    base: dict[str, float | None] = {
        "sharpness": None,
        "exposure": None,
        "motion": None,
        "face": None,
        "speech": None,
        "vlm": None,
    }
    base.update(kwargs)
    return CameraScores(**base)  # type: ignore[arg-type]


def test_frame_metrics() -> None:
    rng = np.random.default_rng(0)
    noise = rng.random((48, 64), dtype=np.float32)
    mid_flat = np.full((48, 64), 0.5, dtype=np.float32)
    black = np.zeros((48, 64), dtype=np.float32)

    assert sharpness_score(mid_flat) == 0.0
    assert sharpness_score(noise) > 0.001
    assert exposure_score(mid_flat) == 1.0
    assert exposure_score(black) == 0.0
    assert motion_score(None, noise) == 0.0
    assert motion_score(mid_flat, mid_flat.copy()) == 0.0
    assert motion_score(mid_flat, noise) > 0.1


def test_normalize() -> None:
    assert normalize([]) == []
    assert normalize([0.0, 0.0]) == [0.0, 0.0]
    out = normalize([1.0, 2.0, 100.0])
    assert out[2] == 1.0
    assert out[0] < 0.05


def test_speech_fractions() -> None:
    assert speech_fractions([(500, 2500)], 4000, 1000) == [0.5, 1.0, 0.5, 0.0]
    assert speech_fractions([], 2000, 1000) == [0.0, 0.0]
    assert speech_fractions([(0, 4000)], 3000, 1000) == [1.0, 1.0, 1.0]


def test_recommend_prefers_speech() -> None:
    per_cam = {
        "cam_a": _scores(sharpness=1.0, exposure=1.0, speech=0.0),
        "cam_b": _scores(sharpness=0.2, exposure=0.5, speech=1.0),
    }
    assert recommend(per_cam) == "cam_b"
    assert composite(per_cam["cam_b"]) > composite(per_cam["cam_a"])


def test_score_project(tmp_path: Path) -> None:
    rng = np.random.default_rng(1)
    noisy = [rng.random((48, 64), dtype=np.float32) for _ in range(3)]
    dark_flat = [np.full((48, 64), 0.02, dtype=np.float32) for _ in range(3)]
    frames_map = {"a.mp4": dark_flat, "b.mp4": noisy}

    def fake_frames(path: Path) -> object:
        return iter(frames_map[path.name])

    def fake_vad(path: Path) -> list[tuple[int, int]]:
        return [(0, 3000)] if path.stem == "cam_b" else []

    now = "2026-01-01T00:00:00+00:00"
    (tmp_path / "project.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "id": str(uuid.uuid4()),
                "name": "test",
                "created_at": now,
                "updated_at": now,
                "cameras": [
                    {"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"},
                    {"id": "cam_b", "label": "B", "path": "raw/b.mp4", "role": "additional"},
                ],
                "settings": {"language": "it", "target_platforms": ["youtube"]},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "analysis" / "wav").mkdir(parents=True)
    (tmp_path / "analysis" / "wav" / "cam_a.wav").touch()
    (tmp_path / "analysis" / "wav" / "cam_b.wav").touch()

    result = score_project(tmp_path, bucket_ms=1000, vad=fake_vad, frames=fake_frames)  # type: ignore[arg-type]

    assert result.bucket_ms == 1000
    assert len(result.buckets) == 3
    assert all(b.recommended_camera_id == "cam_b" for b in result.buckets)
    for bucket in result.buckets:
        for cam_scores in bucket.scores.values():
            for value in (cam_scores.sharpness, cam_scores.exposure, cam_scores.speech):
                assert value is None or 0.0 <= value <= 1.0

    saved = json.loads((tmp_path / "analysis" / "shot_scores.json").read_text(encoding="utf-8"))
    validated = ShotScores.model_validate(saved)
    assert validated.camera_ids == ["cam_a", "cam_b"]
    assert validated.buckets[0].recommended_camera_id == "cam_b"
