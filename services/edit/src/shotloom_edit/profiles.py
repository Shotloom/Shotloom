"""Profili piattaforma: ritmo di taglio, aspect, risoluzione.

Fonte operativa unica: ci leggono sia l'edit engine (Fase 5) sia l'export (Fase 6).
Spec narrative in docs/export-profiles.md.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PlatformProfile:
    platform: str
    aspect: str  # "16:9" | "9:16"
    width: int
    height: int
    min_hold_ms: int  # durata minima di un segmento sulla stessa cam
    max_hold_ms: int  # oltre questa durata sulla stessa cam si stacca per varietà
    max_cuts_per_min: int
    hook: bool  # salta l'intro debole (shorts)


PROFILES: dict[str, PlatformProfile] = {
    "youtube": PlatformProfile("youtube", "16:9", 1920, 1080, 3000, 6000, 10, False),
    "tiktok": PlatformProfile("tiktok", "9:16", 1080, 1920, 1500, 4000, 20, True),
    "instagram": PlatformProfile("instagram", "9:16", 1080, 1920, 1500, 4000, 20, True),
    "facebook": PlatformProfile("facebook", "16:9", 1920, 1080, 2500, 5000, 14, False),
}
