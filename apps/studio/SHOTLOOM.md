# Shotloom Studio (`apps/studio`)

Fork di **OpenCut classic** (`third_party/opencut-classic/apps/web`, MIT) = **editor runtime** Shotloom.

## Regola d’oro

1. **Nessuna feature OpenCut implementata upstream va rimossa** (matrice sezione A).
2. **Nessuna feature Shotloom va persa** (sezione B via bridge).
3. Flusso: home Vite → Analizza/ingest → **OpenCut studio** raffina → Esporta server.

## Stack

- Next.js + `opencut-wasm` (come OpenCut classic)
- Bridge: `src/shotloom/` + `packages/shotloom-bridge`
- API Shotloom FastAPI su `127.0.0.1:8765` — proxy HTTP `/v1` in `next.config.ts`
- WebSocket jobs: `NEXT_PUBLIC_SHOTLOOM_WS_HOST=127.0.0.1:8765` (Next non proxy-a WS)

## Dev

```bash
# API Shotloom (root)
./scripts/bootstrap.sh   # o compose

cd apps/studio
cp .env.example .env.local   # se serve
bun install
bun run dev                  # :3000
```

Dalla home Vite (`:8765` o `:5173`): pulsante **OpenCut** → `/shotloom/launch?shotloom_project_id=…&token=…`.

## Attribution

OpenCut © contributors — MIT. Shotloom adatta multicam automatico / social.
