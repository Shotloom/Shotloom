"""Rigenera i tipi Python (pydantic v2) dai JSON Schema in packages/schemas.

Uso (dalla root del repo, con dev deps installate):

    uv run python scripts/codegen.py

Il codegen TypeScript gira invece via pnpm:

    pnpm codegen

La riga `#   timestamp:` nell'header generato viene rimossa per rendere
l'output deterministico: la CI fallisce se i file generati non sono allineati.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS = ROOT / "packages" / "schemas"
OUT = ROOT / "packages" / "shared" / "python" / "shotloom_types"


def _strip_timestamp(path: Path) -> None:
    lines = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.startswith("#   timestamp:")
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    schemas = sorted(SCHEMAS.glob("*.schema.json"))
    if not schemas:
        print(f"Nessuno schema in {SCHEMAS}", file=sys.stderr)
        return 1
    for schema in schemas:
        target = OUT / f"{schema.name.removesuffix('.schema.json')}.py"
        print(f"{schema.name} -> {target.relative_to(ROOT)}")
        subprocess.run(
            [
                sys.executable,
                "-m",
                "datamodel_code_generator",
                "--input",
                str(schema),
                "--input-file-type",
                "jsonschema",
                "--output",
                str(target),
                "--output-model-type",
                "pydantic_v2.BaseModel",
                "--target-python-version",
                "3.12",
                # emette Field(default=..., ...): il plugin mypy di pydantic riconosce
                # il default come keyword (con positional tratta il campo come required)
                "--use-default-kwarg",
            ],
            check=True,
        )
        _strip_timestamp(target)
    (OUT / "__init__.py").touch()
    print(f"Fatto: {len(schemas)} schemi.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
