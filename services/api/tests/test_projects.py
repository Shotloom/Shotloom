"""Test ProjectRegistry: reidratazione dopo restart API (#11)."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from shotloom_api.projects import ProjectRegistry, UnknownProjectError


def _make_project(root: Path, name: str) -> str:
    d = root / name
    d.mkdir(parents=True)
    pid = str(uuid.uuid4())
    now = "2026-01-01T00:00:00+00:00"
    (d / "project.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "id": pid,
                "name": name,
                "created_at": now,
                "updated_at": now,
                "cameras": [],
                "settings": {"language": "it", "target_platforms": ["youtube"]},
            }
        ),
        encoding="utf-8",
    )
    return pid


def test_registry_rehydrates_after_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHOTLOOM_PROJECTS_DIR", str(tmp_path))
    pid = _make_project(tmp_path, "obama-demo")
    # nuova istanza = mappa in-memory vuota (simula restart dell'API)
    reg = ProjectRegistry()
    assert reg.get(pid) == (tmp_path / "obama-demo").resolve()


def test_registry_unknown_id_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHOTLOOM_PROJECTS_DIR", str(tmp_path))
    _make_project(tmp_path, "altro")  # esiste un progetto, ma non con questo id
    with pytest.raises(UnknownProjectError):
        ProjectRegistry().get(str(uuid.uuid4()))


def test_registry_without_projects_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SHOTLOOM_PROJECTS_DIR", raising=False)
    with pytest.raises(UnknownProjectError):
        ProjectRegistry().get(str(uuid.uuid4()))
