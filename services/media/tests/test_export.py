"""Test export: clip reali generate con ffmpeg, timeline scritta a mano."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from shotloom_media.export import export_project
from shotloom_media.probe import probe


@pytest.fixture(scope="module")
def export_project_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Progetto con 2 cam da 10s e timeline youtube/tiktok da 2 clip."""
    root = tmp_path_factory.mktemp("export_proj")
    raw = root / "raw"
    raw.mkdir()

    def gen(path: Path, freq: int) -> None:
        import subprocess

        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc=duration=10:rate=30:size=320x240",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency={freq}:duration=10",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                str(path),
            ],
            check=True,
            capture_output=True,
        )

    gen(raw / "a.mp4", 440)
    gen(raw / "b.mp4", 880)

    now = "2026-01-01T00:00:00+00:00"
    (root / "project.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "id": str(uuid.uuid4()),
                "name": "export-test",
                "created_at": now,
                "updated_at": now,
                "cameras": [
                    {"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"},
                    {"id": "cam_b", "label": "B", "path": "raw/b.mp4", "role": "additional"},
                ],
                "settings": {"language": "it", "target_platforms": ["youtube", "tiktok"]},
            }
        ),
        encoding="utf-8",
    )

    clips = [
        {
            "camera_id": "cam_b",
            "src_in_ms": 1000,
            "src_out_ms": 6000,
            "timeline_in_ms": 0,
            "timeline_out_ms": 5000,
            "meta": {"ai_generated": True, "user_locked": False, "reason": "test"},
        },
        {
            "camera_id": "cam_a",
            "src_in_ms": 5000,
            "src_out_ms": 10000,
            "timeline_in_ms": 5000,
            "timeline_out_ms": 10000,
            "meta": None,
        },
    ]
    for platform in ("youtube", "tiktok"):
        (root / "timeline").mkdir(exist_ok=True)
        (root / "timeline" / f"edit_{platform}.json").write_text(
            json.dumps(
                {
                    "schema_version": "1.0",
                    "platform": platform,
                    "tracks": [
                        {"id": "program", "kind": "video", "role": "program", "clips": clips},
                        {
                            "id": "audio_mix",
                            "kind": "audio",
                            "role": "mix",
                            "clips": [
                                {
                                    "camera_id": "cam_a",
                                    "src_in_ms": 0,
                                    "src_out_ms": 10000,
                                    "timeline_in_ms": 0,
                                    "timeline_out_ms": 10000,
                                    "meta": None,
                                }
                            ],
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )

    (root / "analysis").mkdir()
    (root / "analysis" / "transcript.srt").write_text(
        "1\n00:00:00,000 --> 00:00:01,500\nCiao mondo\n", encoding="utf-8"
    )
    return root


def test_export_youtube(export_project_dir: Path) -> None:
    out = export_project(export_project_dir, "youtube")
    info = probe(out)
    assert (info.width, info.height) == (1920, 1080)
    assert 9000 <= info.duration_ms <= 11000
    assert info.has_audio
    assert (export_project_dir / "exports" / "youtube.srt").is_file()
    caption = (export_project_dir / "exports" / "youtube.caption.txt").read_text(encoding="utf-8")
    assert "STUB" in caption and "youtube" in caption


def test_export_tiktok_vertical(export_project_dir: Path) -> None:
    out = export_project(export_project_dir, "tiktok")
    info = probe(out)
    assert (info.width, info.height) == (1080, 1920)
    assert 9000 <= info.duration_ms <= 11000
