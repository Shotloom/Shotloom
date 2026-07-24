"""Clip sintetiche per i test: generate con ffmpeg in tmp (mai media committati)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _require_ffmpeg() -> None:
    """Salta tutti i test del modulo se ffmpeg non è installato (macchine dev).

    In CI ffmpeg viene installato esplicitamente dal workflow: lì i test girano davvero.
    """
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg non disponibile")


def _run_ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-y", *args], check=True, capture_output=True)


@pytest.fixture
def cfr_clip(tmp_path: Path) -> Path:
    """2s, 30 fps costanti, con tono audio."""
    out = tmp_path / "cfr.mp4"
    _run_ffmpeg(
        [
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
        ]
    )
    return out


@pytest.fixture
def vfr_clip(tmp_path: Path) -> Path:
    """Clip VFR (frame rate medio diverso dalla base): simula footage da telefono."""
    out = tmp_path / "vfr.mp4"
    _run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=3:rate=30:size=320x240",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3",
            "-vf",
            "select='not(mod(n\\,3))'",
            "-fps_mode",
            "vfr",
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
        ]
    )
    return out
