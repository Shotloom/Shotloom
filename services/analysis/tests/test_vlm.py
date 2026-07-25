"""Test VLM refinement con scorer/grabber finti: niente llama.cpp, niente ffmpeg."""

from __future__ import annotations

import json
from pathlib import Path

from shotloom_analysis import vlm
from shotloom_types.shot_scores import CameraScores, ScoreBucket, ShotScores


def _cam(speech: float, sharp: float, expo: float = 0.5) -> CameraScores:
    return CameraScores(speech=speech, sharpness=sharp, exposure=expo)


def _scores() -> ShotScores:
    return ShotScores(
        schema_version="1.0",
        bucket_ms=1000,
        camera_ids=["cam_a", "cam_b"],
        buckets=[
            # bucket 0: vincitore netto cam_a (gap grande) → NON candidato
            ScoreBucket(
                index=0,
                start_ms=0,
                scores={"cam_a": _cam(1.0, 0.8), "cam_b": _cam(0.0, 0.2)},
                recommended_camera_id="cam_a",
            ),
            # bucket 1: quasi pareggio (gap ~0.03) → candidato; classico direbbe cam_a
            ScoreBucket(
                index=1,
                start_ms=1000,
                scores={"cam_a": _cam(0.5, 0.5), "cam_b": _cam(0.5, 0.4)},
                recommended_camera_id="cam_a",
            ),
            # bucket 2: una sola cam → saltato
            ScoreBucket(
                index=2,
                start_ms=2000,
                scores={"cam_a": _cam(0.5, 0.5)},
                recommended_camera_id="cam_a",
            ),
        ],
    )


def _write_scores(project_dir: Path) -> None:
    (project_dir / "analysis").mkdir(parents=True)
    (project_dir / "analysis" / "shot_scores.json").write_text(
        _scores().model_dump_json(), encoding="utf-8"
    )


def test_select_candidates_only_close_calls() -> None:
    cands = vlm.select_candidates(_scores(), margin=0.15, max_candidates=60)
    assert cands == [1]  # solo il bucket incerto; salta vincitore netto e single-cam


def test_select_candidates_respects_cap() -> None:
    assert vlm.select_candidates(_scores(), margin=0.15, max_candidates=0) == []


def test_refine_flips_recommendation_on_candidate(tmp_path: Path) -> None:
    _write_scores(tmp_path)
    calls: list[tuple[str, int]] = []

    def grab(camera_id: str, start_ms: int) -> bytes:
        calls.append((camera_id, start_ms))
        return camera_id.encode()

    # il VLM preferisce nettamente cam_b
    def scorer(jpeg: bytes) -> float:
        return 0.9 if jpeg == b"cam_b" else 0.1

    result = vlm.refine_scores_with_vlm(tmp_path, scorer=scorer, grab=grab)

    # VLM chiamato SOLO sul bucket candidato (2 cam), non su bucket 0 né 2
    assert {c[1] for c in calls} == {1000}
    b1 = result.buckets[1]
    assert b1.scores["cam_a"].vlm == 0.1
    assert b1.scores["cam_b"].vlm == 0.9
    assert b1.recommended_camera_id == "cam_b"  # ribaltato dal VLM

    # bucket non candidati intatti: nessun vlm, raccomandazione invariata
    assert result.buckets[0].scores["cam_a"].vlm is None
    assert result.buckets[0].recommended_camera_id == "cam_a"

    # persistito su disco
    saved = ShotScores.model_validate(
        json.loads((tmp_path / "analysis" / "shot_scores.json").read_text(encoding="utf-8"))
    )
    assert saved.buckets[1].recommended_camera_id == "cam_b"


def test_refine_keeps_recommendation_when_vlm_agrees(tmp_path: Path) -> None:
    _write_scores(tmp_path)

    # il VLM conferma cam_a (il classico già la preferiva di poco)
    def scorer(jpeg: bytes) -> float:
        return 0.9 if jpeg == b"cam_a" else 0.1

    result = vlm.refine_scores_with_vlm(tmp_path, scorer=scorer, grab=lambda cid, ms: cid.encode())
    assert result.buckets[1].recommended_camera_id == "cam_a"
