# scripts/

Script di supporto sviluppo (non logica di prodotto).

## Dev / toolchain

| Script | Scopo |
|--------|--------|
| `check_toolchain.py` | Verifica Docker, uv, Node, pnpm, GPU (opz.) |
| `codegen.py` | Rigenera tipi Python dagli schemi (TS: `pnpm codegen`) |
| `smoke_pipeline.py` | ingest → sync → asr → edit → export su fixture (in Docker) |

## IssueBeam (GitHub Issues da chat agente)

| Script | Scopo |
|--------|--------|
| `github_issue.py` | CLI: list, create, comment, close, labels, import |
| `agent_feedback.py` | Feedback strutturato per l’agente |

Config: `.env` (`GITHUB_TOKEN`, `GITHUB_REPO`) + `tracker/github_repo` → **Shotloom/Shotloom**.  
Vedi [AGENTS.md](../AGENTS.md) e [tracker/README.md](../tracker/README.md).

Tenere gli script **thin**: la logica vera sta nei `services/`.
