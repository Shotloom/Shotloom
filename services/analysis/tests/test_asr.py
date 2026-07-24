"""Test ASR con modello finto: niente download, niente faster-whisper installato."""

from __future__ import annotations

import hashlib
import json
import uuid
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from shotloom_analysis import asr
from shotloom_analysis.srt import segments_to_srt
from shotloom_types.transcript import Segment, Transcript

SAMPLE_RATE = 16000


@dataclass
class FakeWord:
    start: float
    end: float
    word: str


@dataclass
class FakeSegment:
    id: int
    start: float
    end: float
    text: str
    words: list[FakeWord] | None = None


@dataclass
class FakeInfo:
    language: str


class FakeModel:
    def transcribe(
        self,
        audio: str,
        language: str | None = None,
        word_timestamps: bool = False,
        vad_filter: bool = False,
    ) -> tuple[list[FakeSegment], FakeInfo]:
        assert Path(audio).is_file()
        segments = [
            FakeSegment(
                0,
                0.0,
                1.5,
                " Ciao mondo",
                [FakeWord(0.0, 0.5, " Ciao"), FakeWord(0.5, 1.5, " mondo")],
            ),
            FakeSegment(1, 1.5, 3.0, " seconda frase"),
        ]
        return segments, FakeInfo(language="it")


def _write_wav(path: Path, seconds: float = 0.5) -> None:
    rng = np.random.default_rng(0)
    pcm = (0.1 * rng.standard_normal(int(SAMPLE_RATE * seconds))).astype(np.int16)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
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


def test_transcribe_wav_builds_transcript(tmp_path: Path) -> None:
    wav = tmp_path / "cam_a.wav"
    _write_wav(wav)
    transcript = asr.transcribe_wav(wav, model=FakeModel(), model_size="tiny")

    assert transcript.language == "it"
    assert transcript.model == "faster-whisper-tiny-int8"
    assert transcript.audio_hash == "sha256:" + hashlib.sha256(wav.read_bytes()).hexdigest()
    assert len(transcript.segments) == 2

    first = transcript.segments[0]
    assert (first.start_ms, first.end_ms) == (0, 1500)
    assert first.text == "Ciao mondo"  # niente spazio iniziale
    assert first.words is not None
    assert [w.word for w in first.words] == ["Ciao", "mondo"]
    assert transcript.segments[1].words is None


def test_segments_to_srt() -> None:
    segments = [
        Segment(id=0, start_ms=0, end_ms=1500, text="Ciao mondo"),
        Segment(id=1, start_ms=1500, end_ms=61234, text="seconda frase"),
    ]
    expected = (
        "1\n00:00:00,000 --> 00:00:01,500\nCiao mondo\n"
        "\n"
        "2\n00:00:01,500 --> 00:01:01,234\nseconda frase\n"
    )
    assert segments_to_srt(segments) == expected


def test_transcribe_project_writes_files(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    _write_project(tmp_path)
    _write_wav(tmp_path / "analysis" / "wav" / "cam_a.wav")
    _write_wav(tmp_path / "analysis" / "wav" / "cam_b.wav")  # non deve essere usata
    monkeypatch.setattr(asr, "_load_model", lambda *a, **k: FakeModel())

    transcript = asr.transcribe_project(tmp_path, model_size="tiny")

    saved = json.loads((tmp_path / "analysis" / "transcript.json").read_text(encoding="utf-8"))
    validated = Transcript.model_validate(saved)
    assert validated.language == "it"
    assert len(validated.segments) == 2

    srt = (tmp_path / "analysis" / "transcript.srt").read_text(encoding="utf-8")
    assert "Ciao mondo" in srt
    assert transcript.audio_hash == validated.audio_hash
