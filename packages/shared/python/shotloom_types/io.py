"""Helper scritti a mano attorno ai tipi generati (NON rigenerati dal codegen).

Punto unico per: lettura di project.json, scelta della cam ref, scritture JSON
atomiche (regola anti-sporcizia #6).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .project import Camera, Project, Role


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


def atomic_write_json(path: Path | str, payload: Any) -> None:
    """Scrive JSON su file temporaneo e rinomina: niente file tronchi dopo un crash."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)
