"""Test crop 9:16 smart (#19): rilevamento volto locale + fallback al centro."""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import numpy as np
from shotloom_media.smartcrop import build_face_track, crop_center_x, face_box, face_center_x


def test_face_center_x_blank_is_none() -> None:
    blank = np.zeros((240, 320, 3), dtype=np.uint8)
    assert face_center_x(blank) is None


def test_crop_center_x_no_face_falls_back_to_center(cfr_clip: Path) -> None:
    # clip di test (testsrc, nessun volto) → centro 0.5, cioè center-crop invariato
    assert crop_center_x(cfr_clip, 0, 1000) == 0.5


def test_crop_center_x_missing_file_falls_back_to_center(tmp_path: Path) -> None:
    assert crop_center_x(tmp_path / "nope.mp4", 0, 1000) == 0.5


def test_face_box_blank_is_none() -> None:
    assert face_box(np.zeros((240, 320, 3), dtype=np.uint8)) is None


def test_build_face_track_no_faces(tmp_path: Path, cfr_clip: Path) -> None:
    (tmp_path / "raw").mkdir()
    shutil.copy(cfr_clip, tmp_path / "raw" / "a.mp4")
    (tmp_path / "project.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "id": str(uuid.uuid4()),
                "name": "solo",
                "created_at": "2026-01-01T00:00:00+00:00",
                "updated_at": "2026-01-01T00:00:00+00:00",
                "cameras": [{"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"}],
                "settings": {"language": "it", "target_platforms": ["youtube"]},
            }
        ),
        encoding="utf-8",
    )
    out = build_face_track(tmp_path)
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["camera_id"] == "cam_a"
    assert data["boxes"] == {}  # testsrc: nessun volto
