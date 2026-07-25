"""Model download manager (Fase 9): scarica i GGUF nel volume/cartella modelli.

Docker non scarica i modelli nell'immagine (sarebbe enorme e la CI la ricostruirebbe
ogni volta): l'immagine resta leggera e i pesi vivono nel volume `models:` montato,
scaricati **una volta** con questo comando — identico in Docker e nativo.

- Manifest a tier (`baseline` / `quality`): vedi models.manifest.json nel package.
- sha256 opzionale: se presente verifica; se assente lo calcola e avvisa (pinning debole).
- Ripresa del download e skip se il file è già presente e valido.
- `fetcher` iniettabile: i test non toccano la rete.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from collections.abc import Callable
from importlib.resources import files
from pathlib import Path
from typing import Any

HF_URL = "https://huggingface.co/{repo}/resolve/{revision}/{file}"
MODELS_DIR_ENV = "SHOTLOOM_MODELS_DIR"

# (url, destinazione) -> scrive il file. Default: HTTP con ripresa.
Fetcher = Callable[[str, Path], None]


def default_manifest_path() -> Path:
    return Path(str(files("shotloom_cli").joinpath("models.manifest.json")))


def load_manifest(path: Path | str | None = None) -> dict[str, Any]:
    p = Path(path) if path else default_manifest_path()
    return json.loads(p.read_text(encoding="utf-8"))


def models_dir(explicit: Path | str | None = None) -> Path:
    if explicit:
        return Path(explicit)
    return Path(os.environ.get(MODELS_DIR_ENV, Path.home() / ".shotloom" / "models"))


def resolve_entries(
    manifest: dict[str, Any], targets: list[str], tier: str
) -> list[dict[str, Any]]:
    """Voci-file da scaricare per i domini richiesti e il tier scelto."""
    entries: list[dict[str, Any]] = []
    for target in targets:
        spec = manifest.get(target)
        if spec is None:
            raise ValueError(f"target sconosciuto nel manifest: {target}")
        if spec.get("auto"):
            continue  # es. ASR: scaricato dal runtime al primo uso
        tiers = spec.get("tiers", {})
        if tier not in tiers:
            available = ", ".join(sorted(tiers)) or "(nessuno)"
            raise ValueError(f"tier '{tier}' assente per {target}; disponibili: {available}")
        entries.extend(tiers[tier])
    return entries


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _http_fetch(url: str, dest: Path) -> None:  # pragma: no cover - richiede rete
    """Download HTTP con ripresa via Range su file .part, poi rename atomico."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    pos = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={pos}-"} if pos else {}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req) as resp:  # noqa: S310 - URL da manifest fidato
        resumed = pos > 0 and resp.status == 206
        mode = "ab" if resumed else "wb"
        with part.open(mode) as f:
            while chunk := resp.read(1 << 20):
                f.write(chunk)
    part.replace(dest)


def pull(
    *,
    targets: list[str],
    tier: str = "baseline",
    dest_dir: Path | str | None = None,
    manifest: dict[str, Any] | None = None,
    fetcher: Fetcher | None = None,
    log: Callable[[str], None] = print,
) -> list[Path]:
    """Scarica i modelli richiesti. Ritorna i path locali (nell'ordine del manifest)."""
    manifest = manifest or load_manifest()
    fetch = fetcher or _http_fetch
    root = models_dir(dest_dir)
    entries = resolve_entries(manifest, targets, tier)

    paths: list[Path] = []
    for entry in entries:
        dest = root / entry["dest"]
        expected = entry.get("sha256")
        if dest.is_file() and (expected is None or _sha256(dest) == expected):
            log(f"  = {entry['name']}: già presente ({dest})")
            paths.append(dest)
            continue

        url = HF_URL.format(repo=entry["repo"], revision=entry["revision"], file=entry["file"])
        log(f"  ↓ {entry['name']}: {url}")
        fetch(url, dest)

        actual = _sha256(dest)
        if expected is None:
            log(f"    sha256 non pinnato → {actual} (aggiungilo al manifest per bloccarlo)")
        elif actual != expected:
            dest.unlink(missing_ok=True)
            raise ValueError(
                f"checksum errato per {entry['name']}: atteso {expected}, ottenuto {actual}"
            )
        paths.append(dest)
    return paths
