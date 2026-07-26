"""Test crop 9:16 smart (#19): rilevamento volto locale + fallback al centro."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from shotloom_media.smartcrop import crop_center_x, face_center_x


def test_face_center_x_blank_is_none() -> None:
    blank = np.zeros((240, 320, 3), dtype=np.uint8)
    assert face_center_x(blank) is None


def test_crop_center_x_no_face_falls_back_to_center(cfr_clip: Path) -> None:
    # clip di test (testsrc, nessun volto) → centro 0.5, cioè center-crop invariato
    assert crop_center_x(cfr_clip, 0, 1000) == 0.5


def test_crop_center_x_missing_file_falls_back_to_center(tmp_path: Path) -> None:
    assert crop_center_x(tmp_path / "nope.mp4", 0, 1000) == 0.5
