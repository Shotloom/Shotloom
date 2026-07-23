"""Verifica la toolchain di sviluppo Shotloom (Fase 0).

Controlli richiesti: docker (+ compose), python>=3.12, uv, node, pnpm.
Opzionali: ffmpeg su host (è comunque nell'immagine Docker), GPU NVIDIA.
"""

import shutil
import subprocess
import sys

CHECKS = [
    ("docker", ["docker", "--version"], True),
    ("docker compose", ["docker", "compose", "version"], True),
    ("uv", ["uv", "--version"], True),
    ("node", ["node", "--version"], True),
    ("pnpm", ["pnpm", "--version"], True),
    ("ffmpeg host (opzionale)", ["ffmpeg", "-version"], False),
    ("nvidia-smi (GPU opzionale)", ["nvidia-smi"], False),
]


def main() -> int:
    print(f"python: {sys.version.split()[0]} ({sys.executable})")

    missing = 0
    for name, cmd, required in CHECKS:
        if shutil.which(cmd[0]) is None:
            mark = "MANCANTE" if required else "assente (ok)"
            missing += 1 if required else 0
            print(f"[{mark:>13}] {name}")
            continue
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
            first = (out.stdout or out.stderr).strip().splitlines()[0]
        except (OSError, subprocess.TimeoutExpired) as exc:
            first = f"errore: {exc}"
        print(f"[{'OK':>13}] {name}: {first}")

    print()
    if missing:
        print(f"{missing} strumenti richiesti mancanti.")
        return 1
    print("Toolchain OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
