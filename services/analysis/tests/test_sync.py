"""Test sync audio: segnali sintetici con offset noto (nessun media committato)."""

from __future__ import annotations

import json
import uuid
import wave
from pathlib import Path

import numpy as np
from shotloom_analysis.sync import SAMPLE_RATE, read_wav_mono, sync_project, xcorr_offset_ms

PAD = 8000
N = 32000  # 2s @ 16 kHz


def _base_signal() -> np.ndarray:
    rng = np.random.default_rng(42)
    return rng.standard_normal(PAD * 2 + N + 2000).astype(np.float32)


def _write_wav(path: Path, samples: np.ndarray, rate: int = SAMPLE_RATE) -> None:
    peak = float(np.max(np.abs(samples)))
    if peak > 0.99:
        samples = samples / peak * 0.99
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())


def _shifted(sig: np.ndarray, lag_samples: int) -> np.ndarray:
    """Segmento di N campioni; lag > 0 = cam "iniziata prima" (waveform ritardata)."""
    return sig[PAD - lag_samples : PAD - lag_samples + N]


def test_xcorr_cam_started_earlier() -> None:
    base = _base_signal()
    lag = int(0.412 * SAMPLE_RATE)  # 412 ms
    ref = _shifted(base, 0)
    cam = _shifted(base, lag) + 0.01 * np.random.default_rng(7).standard_normal(N)
    offset_ms, confidence = xcorr_offset_ms(ref, cam.astype(np.float32))
    assert abs(offset_ms - (-412)) <= 1
    assert confidence > 0.8


def test_xcorr_cam_started_later() -> None:
    base = _base_signal()
    lag = int(0.088 * SAMPLE_RATE)  # 88 ms
    ref = _shifted(base, 0)
    cam = _shifted(base, -lag)
    offset_ms, confidence = xcorr_offset_ms(ref, cam)
    assert abs(offset_ms - 88) <= 1
    assert confidence > 0.8


def test_xcorr_unrelated_low_confidence() -> None:
    a = np.random.default_rng(1).standard_normal(N)
    b = np.random.default_rng(2).standard_normal(N)
    _, confidence = xcorr_offset_ms(a, b)
    assert confidence < 0.2


def test_read_wav_roundtrip(tmp_path: Path) -> None:
    sig = 0.1 * _shifted(_base_signal(), 0)
    path = tmp_path / "a.wav"
    _write_wav(path, sig)
    loaded = read_wav_mono(path)
    assert loaded.shape == (N,)
    assert float(np.max(np.abs(loaded - sig))) < 1e-3


def test_sync_project_writes_sync_json(tmp_path: Path) -> None:
    base = _base_signal()
    lag = int(0.412 * SAMPLE_RATE)
    _write_wav(tmp_path / "analysis" / "wav" / "cam_a.wav", _shifted(base, 0))
    _write_wav(tmp_path / "analysis" / "wav" / "cam_b.wav", _shifted(base, lag))
    now = "2026-01-01T00:00:00+00:00"
    (tmp_path / "project.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "id": str(uuid.uuid4()),
                "name": "test",
                "created_at": now,
                "updated_at": now,
                "cameras": [
                    {"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"},
                    {"id": "cam_b", "label": "B", "path": "raw/b.mp4", "role": "additional"},
                ],
                "settings": {"language": "it", "target_platforms": ["youtube"]},
            }
        ),
        encoding="utf-8",
    )

    result = sync_project(tmp_path)
    assert result.ref_camera_id == "cam_a"
    assert result.offsets_ms["cam_a"] == 0
    assert abs(result.offsets_ms["cam_b"] + 412) <= 1
    assert result.confidence["cam_b"] > 0.8

    saved = json.loads((tmp_path / "analysis" / "sync.json").read_text(encoding="utf-8"))
    assert saved["method"] == "audio_xcorr"
    assert saved["offsets_ms"]["cam_b"] == result.offsets_ms["cam_b"]
