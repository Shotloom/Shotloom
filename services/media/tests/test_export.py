"""Test export: clip reali generate con ffmpeg, timeline scritta a mano."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from shotloom_edit.profiles import PROFILES
from shotloom_media.export import (
    _branding_paths,
    _remap_srt,
    _subtitle_source,
    _subtitle_style,
    export_project,
)
from shotloom_media.probe import probe
from shotloom_types.project import Project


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


def test_export_multi_segment_audio(export_project_dir: Path) -> None:
    """#23: dopo un ripple la traccia mix ha piu segmenti audio → trim+concat+loudnorm."""
    tl = {
        "schema_version": "1.0",
        "platform": "facebook",
        "tracks": [
            {
                "id": "program",
                "kind": "video",
                "role": "program",
                "clips": [
                    {
                        "camera_id": "cam_a",
                        "src_in_ms": 0,
                        "src_out_ms": 3000,
                        "timeline_in_ms": 0,
                        "timeline_out_ms": 3000,
                        "meta": None,
                    },
                    {
                        "camera_id": "cam_b",
                        "src_in_ms": 6000,
                        "src_out_ms": 9000,
                        "timeline_in_ms": 3000,
                        "timeline_out_ms": 6000,
                        "meta": None,
                    },
                ],
            },
            {
                "id": "audio_mix",
                "kind": "audio",
                "role": "mix",
                "clips": [
                    {
                        "camera_id": "cam_a",
                        "src_in_ms": 0,
                        "src_out_ms": 3000,
                        "timeline_in_ms": 0,
                        "timeline_out_ms": 3000,
                        "meta": None,
                    },
                    {
                        "camera_id": "cam_a",
                        "src_in_ms": 6000,
                        "src_out_ms": 9000,
                        "timeline_in_ms": 3000,
                        "timeline_out_ms": 6000,
                        "meta": None,
                    },
                ],
            },
        ],
    }
    (export_project_dir / "timeline" / "edit_facebook.json").write_text(
        json.dumps(tl), encoding="utf-8"
    )
    out = export_project(export_project_dir, "facebook")
    info = probe(out)
    assert info.has_audio
    assert 5000 <= info.duration_ms <= 7000  # 6s (3 + 3), audio concatenato


def test_export_mixed_resolutions(tmp_path: Path) -> None:
    """Regressione: camere di risoluzioni diverse non devono rompere il concat.

    Prima ogni segmento entrava nel concat con la risoluzione della sua sorgente →
    "input link parameters do not match". Ora la geometria è applicata per-segmento.
    """
    import subprocess

    raw = tmp_path / "raw"
    raw.mkdir()

    def gen(path: Path, size: str, freq: int) -> None:
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"testsrc=duration=4:rate=30:size={size}",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency={freq}:duration=4",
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

    gen(raw / "a.mp4", "640x480", 440)  # 4:3
    gen(raw / "b.mp4", "1280x720", 880)  # 16:9, risoluzione diversa

    now = "2026-01-01T00:00:00+00:00"
    (tmp_path / "project.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "id": str(uuid.uuid4()),
                "name": "mixed",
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
    clips = [
        {
            "camera_id": "cam_a",
            "src_in_ms": 0,
            "src_out_ms": 2000,
            "timeline_in_ms": 0,
            "timeline_out_ms": 2000,
            "meta": None,
        },
        {
            "camera_id": "cam_b",
            "src_in_ms": 0,
            "src_out_ms": 2000,
            "timeline_in_ms": 2000,
            "timeline_out_ms": 4000,
            "meta": None,
        },
    ]
    (tmp_path / "timeline").mkdir()
    (tmp_path / "timeline" / "edit_youtube.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "platform": "youtube",
                "tracks": [{"id": "program", "kind": "video", "role": "program", "clips": clips}],
            }
        ),
        encoding="utf-8",
    )

    out = export_project(tmp_path, "youtube")
    info = probe(out)
    assert (info.width, info.height) == (1920, 1080)
    assert 3000 <= info.duration_ms <= 5000


# --- sottotitoli #3: filtergraph deterministico con run_ffmpeg mockato ----------


def _mini_project(root: Path) -> Path:
    """Progetto minimo (senza clip reali): basta per il filtergraph con ffmpeg mock."""
    now = "2026-01-01T00:00:00+00:00"
    (root / "project.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "id": str(uuid.uuid4()),
                "name": "subs",
                "created_at": now,
                "updated_at": now,
                "cameras": [
                    {"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"},
                ],
                "settings": {"language": "it", "target_platforms": ["youtube"]},
            }
        ),
        encoding="utf-8",
    )
    clip = {
        "camera_id": "cam_a",
        "src_in_ms": 0,
        "src_out_ms": 5000,
        "timeline_in_ms": 0,
        "timeline_out_ms": 5000,
        "meta": None,
    }
    (root / "timeline").mkdir()
    (root / "timeline" / "edit_youtube.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "platform": "youtube",
                "tracks": [
                    {"id": "program", "kind": "video", "role": "program", "clips": [clip]},
                    {"id": "mix", "kind": "audio", "role": "mix", "clips": [clip]},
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


def _capture(monkeypatch: pytest.MonkeyPatch) -> list[tuple[list[str], str | None]]:
    calls: list[tuple[list[str], str | None]] = []

    def fake(args: list[str], *, cwd: str | None = None) -> None:
        calls.append((args, cwd))
        # crea il file di output atteso (ultimo arg): l'export fa un rename atomico
        # tmp -> finale (#38), che senza il file fallirebbe
        Path(args[-1]).write_bytes(b"")

    monkeypatch.setattr("shotloom_media.export.run_ffmpeg", fake)
    return calls


def _filter_complex(args: list[str]) -> str:
    return args[args.index("-filter_complex") + 1]


def test_export_burn_adds_subtitles_filter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _mini_project(tmp_path)
    calls = _capture(monkeypatch)
    export_project(root, "youtube", subtitles_mode="burn")
    args, cwd = calls[-1]
    fc = _filter_complex(args)
    assert "subtitles=filename='youtube.srt'" in fc
    assert args[args.index("-map") + 1] == "[vsub]"
    assert cwd == str(root / "exports")
    assert (root / "exports" / "youtube.srt").is_file()  # copiato prima del burn


def test_export_off_writes_no_srt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _mini_project(tmp_path)
    calls = _capture(monkeypatch)
    export_project(root, "youtube", subtitles_mode="off")
    args, cwd = calls[-1]
    assert "subtitles=" not in _filter_complex(args)
    assert args[args.index("-map") + 1] == "[vout]"
    assert cwd is None
    assert not (root / "exports" / "youtube.srt").exists()


def test_export_sidecar_copies_srt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _mini_project(tmp_path)
    calls = _capture(monkeypatch)
    export_project(root, "youtube", subtitles_mode="sidecar")
    assert "subtitles=" not in _filter_complex(calls[-1][0])
    assert (root / "exports" / "youtube.srt").is_file()


def test_export_prefers_translated_srt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _mini_project(tmp_path)
    (root / "analysis" / "subtitles.srt").write_text(
        "1\n00:00:00,000 --> 00:00:01,000\nHello world\n", encoding="utf-8"
    )
    _capture(monkeypatch)
    export_project(root, "youtube", subtitles_mode="sidecar")
    assert "Hello world" in (root / "exports" / "youtube.srt").read_text(encoding="utf-8")


def test_subtitle_source_prefers_translated(tmp_path: Path) -> None:
    (tmp_path / "analysis").mkdir()
    assert _subtitle_source(tmp_path) is None
    (tmp_path / "analysis" / "transcript.srt").write_text("x", encoding="utf-8")
    assert _subtitle_source(tmp_path).name == "transcript.srt"  # type: ignore[union-attr]
    (tmp_path / "analysis" / "subtitles.srt").write_text("y", encoding="utf-8")
    assert _subtitle_source(tmp_path).name == "subtitles.srt"  # type: ignore[union-attr]


def test_subtitle_style_safe_area_per_format() -> None:
    assert "MarginV=55" in _subtitle_style(PROFILES["tiktok"])  # verticale: lower third
    assert "MarginV=40" in _subtitle_style(PROFILES["youtube"])


def test_remap_srt_drops_and_shifts() -> None:
    """#30: sottotitoli fuori dalle finestre tenute spariscono, il resto è compattato."""
    # ref: [2000,5000)->tl[0,3000)  e  [8000,10000)->tl[3000,5000) (buco 5-8s escluso)
    ref = [(2000, 5000, 0, 3000), (8000, 10000, 3000, 5000)]
    srt = (
        "1\n00:00:00,000 --> 00:00:01,000\nfuori\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\ndentro1\n\n"
        "3\n00:00:08,500 --> 00:00:09,500\ndentro2\n"
    )
    out = _remap_srt(srt, ref)
    assert "fuori" not in out
    assert "00:00:01,000 --> 00:00:02,000\ndentro1" in out
    assert "00:00:03,500 --> 00:00:04,500\ndentro2" in out


# --- intro/outro per piattaforma (#17) ----------------------------------------


def _brand_project(root: Path) -> None:
    now = "2026-01-01T00:00:00+00:00"
    (root / "project.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "id": str(uuid.uuid4()),
                "name": "brand",
                "created_at": now,
                "updated_at": now,
                "cameras": [{"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"}],
                "settings": {
                    "language": "it",
                    "target_platforms": ["youtube"],
                    "branding": {
                        "youtube": {"intro": "branding/intro.mp4", "outro": "branding/outro.mp4"}
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    clip = {
        "camera_id": "cam_a",
        "src_in_ms": 0,
        "src_out_ms": 5000,
        "timeline_in_ms": 0,
        "timeline_out_ms": 5000,
        "meta": None,
    }
    (root / "timeline").mkdir()
    (root / "timeline" / "edit_youtube.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "platform": "youtube",
                "tracks": [
                    {"id": "program", "kind": "video", "role": "program", "clips": [clip]},
                    {"id": "mix", "kind": "audio", "role": "mix", "clips": [clip]},
                ],
            }
        ),
        encoding="utf-8",
    )


def _gen_av(path: Path, seconds: int, freq: int) -> None:
    import subprocess

    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=duration={seconds}:rate=30:size=320x240",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:duration={seconds}",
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


def test_export_with_intro_outro(tmp_path: Path) -> None:
    _gen_av(tmp_path / "raw" / "a.mp4", 5, 440)
    _gen_av(tmp_path / "branding" / "intro.mp4", 2, 300)
    _gen_av(tmp_path / "branding" / "outro.mp4", 1, 200)
    _brand_project(tmp_path)

    out = export_project(tmp_path, "youtube")
    info = probe(out)
    assert (info.width, info.height) == (1920, 1080)
    assert info.has_audio
    assert 7500 <= info.duration_ms <= 8500  # 5 (program) + 2 (intro) + 1 (outro)

    # override per singolo render: senza sigla torna ~5s, invariato
    out2 = export_project(tmp_path, "youtube", branding=False, out_path=tmp_path / "nob.mp4")
    assert 4500 <= probe(out2).duration_ms <= 5500


def _project_with_branding(root: Path) -> Project:
    return Project.model_validate(
        {
            "schema_version": "1.0",
            "id": str(uuid.uuid4()),
            "name": "b",
            "created_at": "2026-01-01T00:00:00+00:00",
            "updated_at": "2026-01-01T00:00:00+00:00",
            "cameras": [{"id": "cam_a", "label": "A", "path": "raw/a.mp4", "role": "ref"}],
            "settings": {
                "language": "it",
                "target_platforms": ["youtube"],
                "branding": {
                    "youtube": {"intro": "branding/i.mp4", "outro": "branding/missing.mp4"}
                },
            },
        }
    )


def test_branding_paths_resolves_and_ignores(tmp_path: Path) -> None:
    (tmp_path / "branding").mkdir()
    (tmp_path / "branding" / "i.mp4").write_bytes(b"x")
    proj = _project_with_branding(tmp_path)

    intro, outro = _branding_paths(proj, tmp_path, "youtube", True)
    assert intro is not None and intro.name == "i.mp4"
    assert outro is None  # file mancante → ignorato
    assert _branding_paths(proj, tmp_path, "youtube", False) == (None, None)  # override off
    assert _branding_paths(proj, tmp_path, "tiktok", True) == (None, None)  # nessuna entry


def test_smart_crop_geom_tracks_face_x() -> None:
    from shotloom_media.export import _smart_crop_geom

    g = _smart_crop_geom(PROFILES["tiktok"], 0.75)
    assert g.startswith("crop=in_h*1080/1920:in_h:x=clip(in_w*0.7500")
    assert "scale=1080:1920" in g
    # cx fuori range → clamp a [0,1]
    assert "1.0000" in _smart_crop_geom(PROFILES["tiktok"], 2.0)
    assert "0.0000" in _smart_crop_geom(PROFILES["tiktok"], -1.0)


def test_viewport_geom_applies_crop() -> None:
    from shotloom_media.export import _viewport_geom
    from shotloom_types.timeline import Crop

    g = _viewport_geom(PROFILES["youtube"], Crop(x=0.1, y=0.0, w=0.8, h=0.8))
    assert g.startswith("crop=in_w*0.8000:in_h*0.8000:in_w*0.1000:in_h*0.0000")
    assert "scale=1920:1080" in g and "pad=1920:1080" in g
