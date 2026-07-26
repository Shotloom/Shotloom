"""Qualità audio per camera → analysis/audio_scores.json (per la modalità best_mic, #2).

Metrica leggera dai WAV 16 kHz già estratti in ingest: livello (RMS), picco,
clipping. Score = livello penalizzato dal clipping → chi ha il mic più pulito e
presente vince. Nessuno schema JSON dedicato (artefatto interno, come waveform).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from shotloom_types.io import atomic_write_json, load_project

from .sync import read_wav_mono

CLIP_THRESHOLD = 0.98


def score_wav(path: Path | str) -> dict[str, float]:
    x = read_wav_mono(path).astype(np.float64)
    if x.size == 0:
        return {"rms": 0.0, "peak": 0.0, "clipping": 0.0, "score": 0.0}
    rms = float(np.sqrt(np.mean(x * x)))
    peak = float(np.max(np.abs(x)))
    clipping = float(np.mean(np.abs(x) > CLIP_THRESHOLD))
    # forte e pulito: il clipping penalizza forte (una traccia satura non deve vincere
    # solo perché è la più alta di livello)
    score = rms * max(0.0, 1.0 - 4.0 * clipping)
    return {
        "rms": round(rms, 5),
        "peak": round(peak, 5),
        "clipping": round(clipping, 5),
        "score": round(score, 5),
    }


def analyze_audio_quality(project_dir: Path | str) -> dict[str, Any]:
    """Calcola lo score audio di ogni cam e scrive analysis/audio_scores.json."""
    project_dir = Path(project_dir)
    project = load_project(project_dir)
    wav_dir = project_dir / "analysis" / "wav"
    scores: dict[str, dict[str, float]] = {}
    for cam in project.cameras:
        wav = wav_dir / f"{cam.id}.wav"
        if wav.is_file():
            scores[cam.id] = score_wav(wav)
    # a parità di score, ordine deterministico per id
    best = max(sorted(scores), key=lambda c: scores[c]["score"], default=None)
    result: dict[str, Any] = {
        "schema_version": "1.0",
        "scores": scores,
        "best_camera_id": best,
    }
    atomic_write_json(project_dir / "analysis" / "audio_scores.json", result)
    return result
