"""Registry dei progetti aperti in questa sessione API.

Mappa in-memory `project_id → cartella`; su miss (es. dopo un restart dell'API,
quando la mappa è vuota) si **reidrata** scansionando `SHOTLOOM_PROJECTS_DIR` per
il `project.json` con quell'id. Così `POST /jobs` non torna 404 dopo un riavvio
del container (#11) senza dover ri-registrare la cartella a mano.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path
from typing import Any

from shotloom_media.ingest import create_project
from shotloom_types.project import Project

PROJECTS_DIR_ENV = "SHOTLOOM_PROJECTS_DIR"
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify_project_name(name: str) -> str:
    """Nome display → slug filesystem sicuro sotto SHOTLOOM_PROJECTS_DIR (#40)."""
    norm = unicodedata.normalize("NFKD", name.strip())
    ascii_ = norm.encode("ascii", "ignore").decode("ascii").lower()
    slug = _SLUG_RE.sub("-", ascii_).strip("-")
    return slug or "progetto"


def allocate_project_dir(name: str) -> Path:
    """Cartella unica sotto SHOTLOOM_PROJECTS_DIR (nome → slug, collision-safe)."""
    root = os.environ.get(PROJECTS_DIR_ENV)
    if not root:
        raise ValueError(
            f"{PROJECTS_DIR_ENV} non impostato: crea un progetto per nome richiede la cartella progetti"
        )
    root_path = Path(root)
    root_path.mkdir(parents=True, exist_ok=True)
    base = slugify_project_name(name)
    candidate = root_path / base
    if not candidate.exists():
        return candidate
    for i in range(2, 1000):
        alt = root_path / f"{base}-{i}"
        if not alt.exists():
            return alt
    raise ValueError(f"troppe cartelle con prefisso {base!r}")


def list_projects() -> list[dict[str, Any]]:
    """Progetti trovati sotto SHOTLOOM_PROJECTS_DIR (per il picker UI, #12).

    Ordinati per data di aggiornamento, più recenti prima. Vuoto se l'env non è
    impostato (dev nativo senza cartella progetti dedicata).
    """
    root = os.environ.get(PROJECTS_DIR_ENV)
    if not root:
        return []
    root_path = Path(root)
    if not root_path.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for project_json in root_path.glob("*/project.json"):
        try:
            data = json.loads(project_json.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append(
            {
                "id": str(data.get("id", "")),
                "name": str(data.get("name") or project_json.parent.name),
                "dir": str(project_json.parent.resolve()),
                "updated_at": str(data.get("updated_at", "")),
                "cameras": len(data.get("cameras", [])),
            }
        )
    out.sort(key=lambda p: str(p.get("updated_at", "")), reverse=True)
    return out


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
