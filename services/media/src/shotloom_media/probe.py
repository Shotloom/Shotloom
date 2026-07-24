"""Probe di un file media via ffprobe, incluso detect VFR."""

from __future__ import annotations

import json
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from .ffmpeg import run_ffprobe_json


@dataclass(frozen=True)
class MediaInfo:
    path: Path
    duration_ms: int
    width: int
    height: int
    fps: float  # frame rate medio effettivo
    base_fps: float  # frame rate dichiarato dal container (r_frame_rate)
    vfr: bool
    has_audio: bool
    video_codec: str


def _rate(value: str | None) -> float:
    """Converte 'num/den' di ffprobe in float (0.0 se assente/zero)."""
    if not value or value == "0/0":
        return 0.0
    return float(Fraction(value))


def probe(path: Path | str) -> MediaInfo:
    path = Path(path)
    data = json.loads(run_ffprobe_json(["-show_format", "-show_streams", str(path)]))
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError(f"nessuno stream video in {path}")
    has_audio = any(s.get("codec_type") == "audio" for s in streams)

    base_fps = _rate(video.get("r_frame_rate"))
    avg_fps = _rate(video.get("avg_frame_rate")) or base_fps
    duration_s = float(data.get("format", {}).get("duration", 0.0))
    # VFR: frame rate medio diverso da quello base (tipico dei clip da telefono)
    vfr = abs(base_fps - avg_fps) > 0.01

    return MediaInfo(
        path=path,
        duration_ms=int(duration_s * 1000),
        width=int(video.get("width", 0)),
        height=int(video.get("height", 0)),
        fps=round(avg_fps, 3),
        base_fps=round(base_fps, 3),
        vfr=vfr,
        has_audio=has_audio,
        video_codec=str(video.get("codec_name", "")),
    )
