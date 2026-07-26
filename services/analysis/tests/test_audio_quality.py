"""Test qualità audio per best_mic (#2): niente modelli, WAV sintetici."""

from __future__ import annotations

import json
import uuid
import wave
from array import array
from pathlib import Path

import numpy as np
from shotloom_analysis.audio_quality import analyze_audio_quality

SR = 16000


def _write_wav(path: Path, amp: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    t = np.arange(SR) / SR
    # clip a ±1 prima della scala: amp>1 satura (simula clipping) senza overflow int16
    pcm = (np.clip(amp * np.sin(2 * np.pi * 440 * t), -1.0, 1.0) * 32767).astype(np.int16)
    samples = array("h", pcm.tolist())
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(samples.tobytes())


def _project(root: Path) -> None:
    now = "2026-01-01T00:00:00+00:00"
    (root / "project.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "id": str(uuid.uuid4()),
                "name": "aq",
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


def test_best_mic_is_the_loudest_clean(tmp_path: Path) -> None:
    _project(tmp_path)
    _write_wav(tmp_path / "analysis" / "wav" / "cam_a.wav", 0.05)  # debole
    _write_wav(tmp_path / "analysis" / "wav" / "cam_b.wav", 0.35)  # forte e pulito
    result = analyze_audio_quality(tmp_path)

    assert result["best_camera_id"] == "cam_b"
    assert result["scores"]["cam_b"]["score"] > result["scores"]["cam_a"]["score"]
    saved = json.loads((tmp_path / "analysis" / "audio_scores.json").read_text(encoding="utf-8"))
    assert saved["best_camera_id"] == "cam_b"


def test_clipping_penalizes_score(tmp_path: Path) -> None:
    _project(tmp_path)
    _write_wav(tmp_path / "analysis" / "wav" / "cam_a.wav", 0.3)  # pulito
    _write_wav(tmp_path / "analysis" / "wav" / "cam_b.wav", 2.0)  # saturo (clipping)
    result = analyze_audio_quality(tmp_path)
    assert result["scores"]["cam_b"]["clipping"] > 0.5
    assert result["best_camera_id"] == "cam_a"  # il saturo non vince
