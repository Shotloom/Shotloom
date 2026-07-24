# packages/shared

Tipi **generati** dai JSON Schema di `packages/schemas` + util leggere condivise.

## Layout

| Path | Contenuto | Comando |
|------|-----------|---------|
| `python/shotloom_types/` | modelli pydantic v2 | `uv run python scripts/codegen.py` |
| `python/shotloom_types/io.py` | helper scritti a mano (load_project, ref_camera, atomic_write_json) | — |
| `typescript/` | tipi TS | `pnpm codegen` (dalla root) |

## Regola

Mai modificare i file generati a mano: si cambia lo schema in `packages/schemas` e si rigenera. La CI fallisce se i tipi non sono allineati.

I servizi devono dipendere da qui, non copiare struct a mano.
