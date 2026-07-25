"""Test caption LLM con modello finto: niente llama.cpp, niente download."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from shotloom_edit import caption
from shotloom_types.transcript import Segment, Transcript


class FakeModel:
    """Registra l'ultimo prompt e risponde in modo deterministico."""

    def __init__(self) -> None:
        self.last_prompt = ""

    def complete(self, prompt: str) -> str:
        self.last_prompt = prompt
        return "Titolo: Ciao\nTesto: un post\nHashtag: #a #b"


def _transcript() -> Transcript:
    return Transcript(
        schema_version="1.0",
        language="it",
        model="fake",
        audio_hash="sha256:x",
        segments=[
            Segment(id=0, start_ms=0, end_ms=1500, text="Oggi parliamo di montaggio video"),
            Segment(id=1, start_ms=1500, end_ms=3000, text="con più camere"),
        ],
    )


def _write_project(project_dir: Path, platforms: list[str]) -> None:
    now = "2026-01-01T00:00:00+00:00"
    (project_dir / "project.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "id": str(uuid.uuid4()),
                "name": "capt",
                "created_at": now,
                "updated_at": now,
                "cameras": [{"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"}],
                "settings": {"language": "it", "target_platforms": platforms},
            }
        ),
        encoding="utf-8",
    )


def test_build_prompt_is_platform_and_language_aware() -> None:
    tr = _transcript()
    it = caption.build_prompt(tr, "tiktok", "it")
    assert "tiktok" in it
    assert "montaggio video" in it  # la trascrizione entra nel prompt
    assert caption.SPECS["tiktok"].tone in it
    assert "italiano" in it
    en = caption.build_prompt(tr, "youtube", "en")
    assert "English" in en and "youtube" in en


def test_build_prompt_unknown_language_falls_back_to_english() -> None:
    prompt = caption.build_prompt(_transcript(), "youtube", "xx")
    assert "English" in prompt


def test_generate_caption_uses_model() -> None:
    model = FakeModel()
    out = caption.generate_caption(_transcript(), "instagram", language="it", model=model)
    assert out.endswith("\n")
    assert "Titolo: Ciao" in out
    assert "instagram" in model.last_prompt


def test_generate_caption_rejects_unknown_platform() -> None:
    with pytest.raises(ValueError, match="piattaforma sconosciuta"):
        caption.generate_caption(_transcript(), "myspace", language="it", model=FakeModel())


def test_build_captions_writes_files(tmp_path: Path) -> None:
    _write_project(tmp_path, ["youtube", "tiktok"])
    (tmp_path / "analysis").mkdir()
    (tmp_path / "analysis" / "transcript.json").write_text(
        _transcript().model_dump_json(), encoding="utf-8"
    )

    result = caption.build_captions(tmp_path, model=FakeModel())

    assert set(result) == {"youtube", "tiktok"}
    for platform in ("youtube", "tiktok"):
        path = tmp_path / "exports" / f"{platform}.caption.txt"
        assert path.is_file()
        assert "Titolo: Ciao" in path.read_text(encoding="utf-8")


def test_build_captions_requires_transcript(tmp_path: Path) -> None:
    _write_project(tmp_path, ["youtube"])
    with pytest.raises(FileNotFoundError, match="trascrizione"):
        caption.build_captions(tmp_path, model=FakeModel())
