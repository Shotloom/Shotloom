"""Fixture per i test API: clip ffmpeg sintetica."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def cfr_clip(tmp_path: Path) -> Path:
    """2s, 30 fps costanti, con tono audio."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg non disponibile")
    out = tmp_path / "cfr.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=2:rate=30:size=320x240",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(out),
        ],
        check=True,
        capture_output=True,
    )
    return out
