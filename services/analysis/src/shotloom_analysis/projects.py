"""Helper su project.json condivisi dentro analysis (load + cam ref)."""

from __future__ import annotations

import json
from pathlib import Path

from shotloom_types.project import Camera, Project, Role


def load_project(project_dir: Path | str) -> Project:
    project_dir = Path(project_dir)
    return Project.model_validate(
        json.loads((project_dir / "project.json").read_text(encoding="utf-8"))
    )


def ref_camera(project: Project) -> Camera:
    """Cam con role=ref; fallback: la prima. Errore se non ci sono camere."""
    ref = next((c for c in project.cameras if c.role == Role.ref), None)
    if ref is None and project.cameras:
        ref = project.cameras[0]
    if ref is None:
        raise ValueError("nessuna camera nel progetto")
    return ref
