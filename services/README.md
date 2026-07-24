# services/

Backend locale per dominio.

| Service | Ruolo |
|---------|-------|
| `api/` | FastAPI + jobs + WS |
| `cli/` | Entry point `shotloom` (aggrega i domini) |
| `media/` | FFmpeg ingest/proxy/export |
| `analysis/` | sync, ASR, scoring, VLM |
| `edit/` | montaggio + caption |

Ogni service ha il proprio README e (quando creato) `tests/`.
