import json
import uuid
import wave
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from shotloom_analysis import asr
from shotloom_cli.main import main

SAMPLE_RATE = 16000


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


def _write_project(project_dir: Path) -> None:
    now = "2026-01-01T00:00:00+00:00"
    (project_dir / "project.json").write_text(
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


def test_media_ingest_cli(tmp_path: Path, cfr_clip: Path) -> None:
    rc = main(["media", "ingest", str(tmp_path / "proj"), str(cfr_clip)])
    assert rc == 0
    assert (tmp_path / "proj" / "project.json").is_file()


def test_analysis_sync_cli(tmp_path: Path) -> None:
    base = np.random.default_rng(42).standard_normal(48000).astype(np.float32)
    pad, lag, n = 8000, int(0.412 * SAMPLE_RATE), 32000
    _write_wav(tmp_path / "analysis" / "wav" / "cam_a.wav", base[pad : pad + n])
    _write_wav(tmp_path / "analysis" / "wav" / "cam_b.wav", base[pad - lag : pad + n - lag])
    _write_project(tmp_path)

    assert main(["analysis", "sync", str(tmp_path)]) == 0
    saved = json.loads((tmp_path / "analysis" / "sync.json").read_text(encoding="utf-8"))
    assert abs(saved["offsets_ms"]["cam_b"] + 412) <= 1
    assert saved["confidence"]["cam_b"] > 0.8


@dataclass
class _FakeInfo:
    language: str


class _FakeAsrModel:
    def transcribe(self, audio: str, **kwargs: object) -> tuple[list[SimpleNamespace], _FakeInfo]:
        seg = SimpleNamespace(id=0, start=0.0, end=1.0, text=" Ciao", words=None)
        return [seg], _FakeInfo(language="it")


def test_analysis_asr_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write_wav(tmp_path / "analysis" / "wav" / "cam_a.wav", np.zeros(SAMPLE_RATE))
    _write_project(tmp_path)
    monkeypatch.setattr(asr, "_load_model", lambda *a, **k: _FakeAsrModel())

    assert main(["analysis", "asr", str(tmp_path)]) == 0
    saved = json.loads((tmp_path / "analysis" / "transcript.json").read_text(encoding="utf-8"))
    assert saved["language"] == "it"
    assert saved["segments"][0]["text"] == "Ciao"
    assert (tmp_path / "analysis" / "transcript.srt").is_file()
