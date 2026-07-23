# packages/schemas

Contratti JSON di Shotloom (`schema_version` obbligatorio). Draft 2020-12.

## Schemi

| Schema | Usato da |
|--------|----------|
| `project.schema.json` | ogni progetto utente |
| `sync.schema.json` | `services/analysis` |
| `transcript.schema.json` | ASR |
| `shot_scores.schema.json` | scoring / VLM |
| `timeline.schema.json` | `services/edit` + UI |
| `job.schema.json` | `services/api` |

## Regola

Nessun servizio inventa campi nuovi senza aggiornare lo schema qui e il PLAN/docs.  
Dopo ogni modifica: rigenerare i tipi (`uv run python scripts/codegen.py` + `pnpm codegen`) — la CI verifica l’allineamento.
