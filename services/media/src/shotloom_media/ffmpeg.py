"""Wrapper minimale per ffmpeg/ffprobe: unico punto di accesso ai binari."""

from __future__ import annotations

import os
import shutil
import subprocess

FFMPEG = os.environ.get("SHOTLOOM_FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("SHOTLOOM_FFPROBE", "ffprobe")


class FFmpegError(RuntimeError):
    """Comando ffmpeg/ffprobe fallito o binario mancante."""


def _check_binary(name: str) -> None:
    if shutil.which(name) is None:
        raise FFmpegError(
            f"{name} non trovato nel PATH (oppure imposta SHOTLOOM_FFMPEG / SHOTLOOM_FFPROBE)"
        )


def run_ffmpeg(args: list[str], *, cwd: str | None = None) -> None:
    """Esegue ffmpeg con gli argomenti dati; solleva FFmpegError se fallisce.

    `cwd` permette di riferire file (es. l'SRT del burn-in) con nome nudo dentro il
    filtergraph, evitando l'escaping infernale dei path Windows nel filtro subtitles.
    """
    _check_binary(FFMPEG)
    proc = subprocess.run(
        [FFMPEG, "-hide_banner", "-y", *args],
        capture_output=True,
        text=True,
        check=False,
        cwd=cwd,
    )
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-10:])
        raise FFmpegError(f"ffmpeg fallito (rc={proc.returncode}):\n{tail}")


def run_ffprobe_json(args: list[str]) -> str:
    """Esegue ffprobe con output JSON; ritorna stdout."""
    _check_binary(FFPROBE)
    proc = subprocess.run(
        [FFPROBE, "-v", "error", "-print_format", "json", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise FFmpegError(f"ffprobe fallito (rc={proc.returncode}): {proc.stderr.strip()}")
    return proc.stdout
