"""Scritture JSON atomiche (regola anti-sporcizia #6).

Copia voluta di `shotloom_media.jsonio`: analysis non dipende da media.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def atomic_write_json(path: Path | str, payload: Any) -> None:
    """Scrive JSON su file temporaneo e rinomina: niente file tronchi dopo un crash."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)
