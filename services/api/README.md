# services/api

Orchestratore FastAPI: progetti, job, WebSocket progress, artifacts, serve la build statica di `apps/web`.

## Route (tutte con Bearer token, env `SHOTLOOM_TOKEN` o generato a ogni avvio — NFR5)

| Metodo | Path | Scopo |
|--------|------|-------|
| GET | `/health` | healthcheck (aperto) |
| GET | `/v1/status` | verifica token |
| POST | `/v1/projects` | Registra/apre progetto (`{dir, name?}`) |
| GET | `/v1/projects/{id}` | Metadati progetto |
| POST | `/v1/projects/{id}/import` | Ingest clip (`{files: [...]}`) |
| POST | `/v1/projects/{id}/jobs` | Avvia job (`{type, params?}`) |
| GET | `/v1/projects/{id}/jobs/{job_id}` | Stato job |
| GET | `/v1/projects/{id}/timeline/{platform}` | Timeline corrente |
| PUT | `/v1/projects/{id}/timeline/{platform}` | Salva override utente |
| POST | `/v1/projects/{id}/export` | Job export (`{platform, hw?}`) |
| GET | `/v1/projects/{id}/artifacts/{path}` | proxy/exports/analysis/timeline (Range ok) |
| WS | `/v1/ws/jobs/{job_id}?token=` | Eventi `progress` / `completed` / `failed` |

## Job system

- Coda seriale, un job alla volta; worker in **subprocess** (`job_worker.py`) — crash isolati, file `jobs/<id>.json` come fonte di verità (NFR6)
- Il manager rilegge il file job e inoltra gli eventi via WS
- Registry progetti in-memory (v1): dopo un restart ri-registrare con POST `/v1/projects`
- `SHOTLOOM_JOBS_INPROCESS=1` per girare i job in-process (debug/test)
- La `asyncio.Queue` è creata in `start()`: mai condividerla tra event loop diversi

## Avvio

```bash
uv run --package shotloom-api uvicorn shotloom_api.main:app --reload
docker compose up --build   # oppure tutto lo stack
```

## Test

```bash
uv run pytest services/api
```
