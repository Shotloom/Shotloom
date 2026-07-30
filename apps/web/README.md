# @shotloom/web — home / bootstrap

Vite React app: token, lista/crea progetti, ingest, pipeline opzionale.

**Editor OpenCut** = [`apps/studio`](../studio) (non questo package).

```bash
# API su :8765
pnpm --filter @shotloom/web dev     # :5173 con proxy → API

# Apri OpenCut da home: imposta URL studio (default http://127.0.0.1:3000)
# VITE_SHOTLOOM_STUDIO_URL=http://127.0.0.1:3000
```

Pulsante **OpenCut** → `/shotloom/launch` su studio con `shotloom_project_id` + token.
