"""Picchi audio per la UI, letti da WAV PCM 16-bit mono (solo stdlib)."""

from __future__ import annotations

import wave
from array import array
from pathlib import Path


def compute_peaks(wav_path: Path | str, bucket_ms: int = 100) -> list[float]:
    """Max |sample| normalizzato (0..1) per ogni bucket di `bucket_ms` millisecondi."""
    with wave.open(str(wav_path), "rb") as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise ValueError(f"atteso WAV PCM 16-bit mono: {wav_path}")
        rate = w.getframerate()
        raw = w.readframes(w.getnframes())
    samples = array("h")
    samples.frombytes(raw)
    per_bucket = max(1, rate * bucket_ms // 1000)
    return [
        round(max((abs(s) for s in samples[i : i + per_bucket]), default=0) / 32768, 4)
        for i in range(0, len(samples), per_bucket)
    ]
