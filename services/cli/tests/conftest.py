"""Fixture per i test CLI: clip ffmpeg sintetica + progetto con WAV shiftati."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


@pytest.fixture
def cfr_clip(tmp_path: Path) -> Path:
    """2s, 30 fps costanti, con tono audio."""
    if not _ffmpeg_available():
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
