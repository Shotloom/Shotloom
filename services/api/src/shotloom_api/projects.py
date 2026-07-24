"""Registry dei progetti aperti in questa sessione API (in-memory, v1).

Limite v1 documentato: il registry non è persistente — dopo un restart
bisogna ri-registrare la cartella con POST /v1/projects (idempotente).
"""

from __future__ import annotations

from pathlib import Path

from shotloom_media.ingest import create_project
from shotloom_types.project import Project


class UnknownProjectError(KeyError):
    """project_id non presente nel registry."""


class ProjectRegistry:
    """Mappa project_id → cartella progetto."""

    def __init__(self) -> None:
        self._dirs: dict[str, Path] = {}

    def register(self, project_dir: Path | str, name: str | None = None) -> Project:
        project = create_project(project_dir, name)
        self._dirs[str(project.id)] = Path(project_dir).resolve()
        return project

    def get(self, project_id: str) -> Path:
        try:
            return self._dirs[project_id]
        except KeyError:
            raise UnknownProjectError(project_id) from None
