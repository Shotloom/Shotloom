"""Decodifica frame da video via pipe ffmpeg (unico decoder per l'analisi).

I frame escono in grayscale float32 [0,1]: sufficienti per le metriche classiche
(sharpness/exposure/motion) e veloci da produrre. Niente file temporanei.
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from pathlib import Path

import numpy as np

from .ffmpeg import FFMPEG, FFmpegError, _check_binary
from .probe import probe

DEFAULT_WIDTH = 320


def iter_frames(
    video_path: Path | str,
    *,
    fps: float = 1.0,
    width: int = DEFAULT_WIDTH,
) -> Iterator[np.ndarray]:
    """Yield frame (h, w) float32 [0,1] campionati a `fps`, scalati a `width` px."""
    video_path = Path(video_path)
    info = probe(video_path)
    if info.width <= 0 or info.height <= 0:
        raise ValueError(f"dimensioni non valide per {video_path}")
    out_w = width
    out_h = max(2, round(info.height * width / info.width / 2) * 2)  # altezza pari
    frame_size = out_w * out_h

    vf = f"fps={fps},scale={out_w}:{out_h},format=gray"
    cmd = [
        FFMPEG,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-vf",
        vf,
        "-f",
        "rawvideo",
        "-",
    ]
    _check_binary(FFMPEG)
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdout is not None
    try:
        while True:
            buf = proc.stdout.read(frame_size)
            if len(buf) < frame_size:
                break
            frame = np.frombuffer(buf, dtype=np.uint8).reshape(out_h, out_w)
            yield frame.astype(np.float32) / 255.0
    finally:
        proc.stdout.close()
        rc = proc.wait()
    if rc != 0:
        err = proc.stderr.read().decode(errors="replace") if proc.stderr else ""
        raise FFmpegError(f"ffmpeg decode fallito (rc={rc}): {err.strip()[-500:]}")


def grab_jpeg(video_path: Path | str, at_ms: int, *, width: int = 512) -> bytes:
    """Un singolo fotogramma JPEG (RGB) a `at_ms`, scalato a `width` px.

    Serve al VLM (Fase 8), che vuole immagini a colori: il decoder grayscale di
    `iter_frames` non basta. Seek veloce con `-ss` prima di `-i`.
    """
    _check_binary(FFMPEG)
    cmd = [
        FFMPEG,
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{at_ms / 1000:.3f}",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-vf",
        f"scale={width}:-2",
        "-f",
        "image2pipe",
        "-c:v",
        "mjpeg",
        "-q:v",
        "3",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=False)
    if proc.returncode != 0 or not proc.stdout:
        err = proc.stderr.decode(errors="replace")
        raise FFmpegError(f"ffmpeg grab fallito (rc={proc.returncode}): {err.strip()[-500:]}")
    return proc.stdout
