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


def _write_analysis_artifacts(project_dir: Path) -> None:
    (project_dir / "analysis").mkdir(parents=True, exist_ok=True)
    (project_dir / "analysis" / "sync.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "ref_camera_id": "cam_a",
                "offsets_ms": {"cam_a": 0, "cam_b": -412},
                "confidence": {"cam_b": 0.95},
                "method": "audio_xcorr",
            }
        ),
        encoding="utf-8",
    )
    buckets = []
    for i in range(10):
        rec = "cam_b" if i < 5 else "cam_a"
        buckets.append(
            {
                "index": i,
                "start_ms": i * 1000,
                "scores": {
                    cid: {
                        "speech": 1.0 if rec == cid else 0.0,
                        "sharpness": 0.8,
                        "exposure": 0.8,
                    }
                    for cid in ("cam_a", "cam_b")
                },
                "recommended_camera_id": rec,
            }
        )
    (project_dir / "analysis" / "shot_scores.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "bucket_ms": 1000,
                "camera_ids": ["cam_a", "cam_b"],
                "buckets": buckets,
            }
        ),
        encoding="utf-8",
    )


def test_edit_build_cli(tmp_path: Path) -> None:
    _write_project(tmp_path)
    _write_analysis_artifacts(tmp_path)
    assert main(["edit", "build", str(tmp_path)]) == 0
    saved = json.loads((tmp_path / "timeline" / "edit_youtube.json").read_text(encoding="utf-8"))
    program = next(t for t in saved["tracks"] if t["role"] == "program")
    assert len(program["clips"]) == 2
    assert (tmp_path / "timeline" / "edit_youtube.otio").is_file()
