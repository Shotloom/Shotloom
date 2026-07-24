import json
from pathlib import Path

from shotloom_media.ingest import ingest
from shotloom_media.probe import probe
from shotloom_types.project import Project


def test_ingest_creates_project(tmp_path: Path, cfr_clip: Path) -> None:
    project_dir = tmp_path / "proj"
    project = ingest(project_dir, [cfr_clip])

    assert (project_dir / "proxy" / "cam_a.mp4").is_file()
    assert (project_dir / "analysis" / "wav" / "cam_a.wav").is_file()

    waveform = json.loads((project_dir / "analysis" / "waveform" / "cam_a.json").read_text())
    assert waveform["bucket_ms"] == 100
    assert any(p > 0 for p in waveform["peaks"])

    saved = Project.model_validate(
        json.loads((project_dir / "project.json").read_text(encoding="utf-8"))
    )
    assert saved.id == project.id
    assert saved.cameras[0].id == "cam_a"
    assert saved.cameras[0].role.value == "ref"


def test_ingest_normalizes_vfr(tmp_path: Path, vfr_clip: Path) -> None:
    project_dir = tmp_path / "proj"
    project = ingest(project_dir, [vfr_clip])

    cfr = project_dir / "raw" / "cam_a.cfr.mp4"
    assert cfr.is_file()
    assert not probe(cfr).vfr
    assert project.cameras[0].path == "raw/cam_a.cfr.mp4"


def test_ingest_multiple_cameras(tmp_path: Path, cfr_clip: Path, vfr_clip: Path) -> None:
    project_dir = tmp_path / "proj"
    project = ingest(project_dir, [cfr_clip, vfr_clip])
    assert [c.id for c in project.cameras] == ["cam_a", "cam_b"]
    assert [c.role.value for c in project.cameras] == ["ref", "additional"]
