# services/api

Orchestratore FastAPI: progetti, job, WebSocket progress. Serve la build statica di `apps/web`.

## Stato

Skeleton Fase 0: `/health` (aperto) + `/v1/status` (protetto). Auth: Bearer token di sessione — env `SHOTLOOM_TOKEN`, oppure generato a ogni avvio e stampato nei log (NFR5).

## Avvio

```bash
# nativo (dalla root del repo)
uv run --package shotloom-api uvicorn shotloom_api.main:app --reload

# tutto lo stack in Docker
docker compose up --build
```

## Test

```bash
uv run pytest services/api
```
