"""Test sottotitoli/traduzione (#3): niente modelli reali, traduttore finto."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from shotloom_edit.subtitles import (
    build_subtitles,
    parse_translation,
    segments_to_srt,
    translate_segments,
)
from shotloom_types.transcript import Segment, Transcript


class FakeTranslator:
    """Rimanda ogni riga `N. testo` come `N. [target] testo` (mapping 1:1 verificabile)."""

    def __init__(self, target: str = "it") -> None:
        self.target = target
        self.calls = 0

    def complete(self, prompt: str) -> str:
        self.calls += 1
        out = []
        for line in prompt.splitlines():
            m = re.match(r"^(\d+)\.\s+(.*)$", line)
            if m:
                out.append(f"{m.group(1)}. [{self.target}] {m.group(2)}")
        return "\n".join(out)


def _segments(texts: list[str]) -> list[Segment]:
    return [
        Segment(id=i, start_ms=i * 1000, end_ms=i * 1000 + 900, text=t) for i, t in enumerate(texts)
    ]


def test_parse_translation_basic() -> None:
    assert parse_translation("1. Ciao\n2. Mondo\nrumore\n3. !", 3) == {
        1: "Ciao",
        2: "Mondo",
        3: "!",
    }


def test_parse_translation_ignores_out_of_range() -> None:
    assert parse_translation("5. fuori\n0. anche", 3) == {}


def test_translate_segments_preserves_timing() -> None:
    segs = _segments(["hello", "world"])
    out = translate_segments(
        segs, target_language="it", source_language="en", model=FakeTranslator()
    )
    assert [s.text for s in out] == ["[it] hello", "[it] world"]
    assert [(s.id, s.start_ms, s.end_ms) for s in out] == [(0, 0, 900), (1, 1000, 1900)]


def test_translate_segments_missing_line_keeps_original() -> None:
    class Partial:
        def complete(self, prompt: str) -> str:
            return "1. Ciao"  # manca la riga 2

    out = translate_segments(
        _segments(["hello", "world"]), target_language="it", source_language="en", model=Partial()
    )
    assert [s.text for s in out] == ["Ciao", "world"]


def test_segments_to_srt_shape() -> None:
    srt = segments_to_srt(_segments(["uno", "due"]))
    assert srt.startswith("1\n00:00:00,000 --> 00:00:00,900\nuno\n\n2\n")
    assert srt.endswith("due\n")


def _write_project(root: Path, *, transcript_language: str, texts: list[str]) -> None:
    now = "2026-01-01T00:00:00+00:00"
    (root / "project.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "id": str(uuid.uuid4()),
                "name": "subs",
                "created_at": now,
                "updated_at": now,
                "cameras": [{"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"}],
                "settings": {"language": "it", "target_platforms": ["youtube"]},
            }
        ),
        encoding="utf-8",
    )
    (root / "analysis").mkdir(parents=True, exist_ok=True)
    transcript = Transcript(
        schema_version="1.0",
        language=transcript_language,
        model="fake",
        audio_hash="h",
        segments=_segments(texts),
    )
    (root / "analysis" / "transcript.json").write_text(
        json.dumps(transcript.model_dump(mode="json")), encoding="utf-8"
    )


def test_build_subtitles_no_translation_same_language(tmp_path: Path) -> None:
    _write_project(tmp_path, transcript_language="it", texts=["Ciao mondo"])
    # target = parlato → nessun modello necessario (se lo richiedesse, solleverebbe)
    out = build_subtitles(tmp_path, target_language="it")
    assert out == tmp_path / "analysis" / "subtitles.srt"
    assert "Ciao mondo" in out.read_text(encoding="utf-8")


def test_build_subtitles_translates_different_language(tmp_path: Path) -> None:
    _write_project(tmp_path, transcript_language="en", texts=["hello", "world"])
    model = FakeTranslator("it")
    out = build_subtitles(tmp_path, target_language="it", model=model)
    text = out.read_text(encoding="utf-8")
    assert "[it] hello" in text and "[it] world" in text
    assert model.calls == 1
