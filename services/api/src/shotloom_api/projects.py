"""Registry dei progetti aperti in questa sessione API.

Mappa in-memory `project_id → cartella`; su miss (es. dopo un restart dell'API,
quando la mappa è vuota) si **reidrata** scansionando `SHOTLOOM_PROJECTS_DIR` per
il `project.json` con quell'id. Così `POST /jobs` non torna 404 dopo un riavvio
del container (#11) senza dover ri-registrare la cartella a mano.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from shotloom_media.ingest import create_project
from shotloom_types.project import Project

PROJECTS_DIR_ENV = "SHOTLOOM_PROJECTS_DIR"


class UnknownProjectError(KeyError):
    """project_id non presente nel registry né su disco."""


def _scan_for_project(project_id: str) -> Path | None:
    """Cerca `<SHOTLOOM_PROJECTS_DIR>/*/project.json` con id = project_id."""
    root = os.environ.get(PROJECTS_DIR_ENV)
    if not root:
        return None
    root_path = Path(root)
    if not root_path.is_dir():
        return None
    for project_json in root_path.glob("*/project.json"):
        try:
            data = json.loads(project_json.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if str(data.get("id")) == project_id:
            return project_json.parent.resolve()
    return None


class ProjectRegistry:
    """Mappa project_id → cartella progetto (con reidratazione da disco)."""

    def __init__(self) -> None:
        self._dirs: dict[str, Path] = {}

    def register(self, project_dir: Path | str, name: str | None = None) -> Project:
        project = create_project(project_dir, name)
        self._dirs[str(project.id)] = Path(project_dir).resolve()
        return project

    def get(self, project_id: str) -> Path:
        cached = self._dirs.get(project_id)
        if cached is not None:
            return cached
        # mappa vuota dopo un restart: reidrata dal disco invece di 404
        found = _scan_for_project(project_id)
        if found is not None:
            self._dirs[project_id] = found
            return found
        raise UnknownProjectError(project_id)
