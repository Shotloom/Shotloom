# scripts/

Script di supporto sviluppo (non logica di prodotto).

## Previsti

| Script | Scopo |
|--------|--------|
| `check_toolchain.py` | Verifica Docker, uv, Node, pnpm, GPU (opz.) |
| `codegen.py` | Rigenera tipi Python dagli schemi (TS: `pnpm codegen`) |
| `smoke_pipeline.py` | ingest → sync → asr → edit → export su fixture (in Docker) |

Tenere gli script **thin**: la logica vera sta nei `services/`.
