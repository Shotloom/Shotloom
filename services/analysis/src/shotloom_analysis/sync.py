"""Sync multi-cam via cross-correlazione audio (Fase 2).

Legge i WAV 16 kHz mono prodotti da services/media e produce analysis/sync.json.

Convenzione offset (PLAN sez. 8.2): `t_ref = t_cam + offset_ms`.
Una cam che ha iniziato a registrare PRIMA della ref ha offset negativo
(la sua waveform è "ritardata" rispetto alla ref).
"""

from __future__ import annotations

import json
import wave
from array import array
from pathlib import Path

import numpy as np
from shotloom_types.project import Project, Role
from shotloom_types.sync import Method, SyncResult

from .jsonio import atomic_write_json

SAMPLE_RATE = 16000  # WAV prodotti da services/media in ingest
MAX_LAG_S_DEFAULT = 10.0


def read_wav_mono(path: Path | str) -> np.ndarray:
    """WAV PCM 16-bit mono 16 kHz → float32 normalizzato [-1, 1]."""
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2 or w.getnchannels() != 1:
            raise ValueError(f"atteso WAV PCM 16-bit mono: {path}")
        rate = w.getframerate()
        raw = w.readframes(w.getnframes())
    if rate != SAMPLE_RATE:
        raise ValueError(f"sample rate {rate} != {SAMPLE_RATE}: {path}")
    samples = array("h")
    samples.frombytes(raw)
    return np.asarray(samples, dtype=np.float32) / 32768.0


def xcorr_offset_ms(
    ref: np.ndarray,
    cam: np.ndarray,
    sample_rate: int = SAMPLE_RATE,
    max_lag_s: float = MAX_LAG_S_DEFAULT,
) -> tuple[int, float]:
    """Ritorna (offset_ms, confidence). Vedi convenzione nel docstring del modulo.

    La confidence è la correlazione normalizzata sulle sole finestre sovrapposte
    al lag migliore: resta ~1 anche su clip corti con offset grandi. Con overlap
    molto piccolo (lag vicino alla durata) può essere ottimista.
    """
    a = np.asarray(ref, dtype=np.float64) - float(np.mean(ref))
    b = np.asarray(cam, dtype=np.float64) - float(np.mean(cam))
    la, lb = len(a), len(b)
    n = int(2 ** np.ceil(np.log2(la + lb - 1)))
    corr = np.fft.irfft(np.fft.rfft(a, n) * np.conj(np.fft.rfft(b, n)), n)

    # corr[d>0]: la waveform di cam anticipa di d campioni (cam "iniziata dopo" la ref)
    max_lag = int(min(max_lag_s * sample_rate, la - 1, lb - 1))
    lags = np.concatenate([corr[-max_lag:], corr[: max_lag + 1]])
    best = int(np.argmax(lags))
    lag_samples = best - max_lag

    # energia delle sole finestre sovrapposte a questo lag
    ea = np.concatenate([[0.0], np.cumsum(a * a)])
    eb = np.concatenate([[0.0], np.cumsum(b * b)])
    if lag_samples >= 0:
        ov = min(la - lag_samples, lb)
        energy = float((ea[lag_samples + ov] - ea[lag_samples]) * eb[ov])
    else:
        ov = min(la, lb + lag_samples)
        energy = float(ea[ov] * (eb[-lag_samples + ov] - eb[-lag_samples]))
    confidence = float(lags[best] / np.sqrt(energy)) if energy > 0 else 0.0

    offset_ms = int(round(lag_samples * 1000 / sample_rate))
    return offset_ms, max(0.0, min(1.0, confidence))


def sync_project(project_dir: Path | str, max_lag_s: float = MAX_LAG_S_DEFAULT) -> SyncResult:
    """Calcola gli offset di tutte le cam verso la ref e scrive analysis/sync.json."""
    project_dir = Path(project_dir)
    project = Project.model_validate(
        json.loads((project_dir / "project.json").read_text(encoding="utf-8"))
    )
    ref_cam = next((c for c in project.cameras if c.role == Role.ref), None)
    if ref_cam is None and project.cameras:
        ref_cam = project.cameras[0]
    if ref_cam is None:
        raise ValueError("nessuna camera nel progetto")

    wav_dir = project_dir / "analysis" / "wav"
    ref_sig = read_wav_mono(wav_dir / f"{ref_cam.id}.wav")

    offsets: dict[str, int] = {ref_cam.id: 0}
    confidence: dict[str, float] = {}
    for cam in project.cameras:
        if cam.id == ref_cam.id:
            continue
        sig = read_wav_mono(wav_dir / f"{cam.id}.wav")
        offset, conf = xcorr_offset_ms(ref_sig, sig, max_lag_s=max_lag_s)
        offsets[cam.id] = offset
        confidence[cam.id] = round(conf, 3)

    result = SyncResult(
        schema_version="1.0",
        ref_camera_id=ref_cam.id,
        offsets_ms=offsets,
        confidence=confidence,
        method=Method.audio_xcorr,
    )
    atomic_write_json(project_dir / "analysis" / "sync.json", result.model_dump(mode="json"))
    return result
