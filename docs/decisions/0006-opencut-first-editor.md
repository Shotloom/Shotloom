# ADR 0006 — Editor OpenCut-first, prodotto Shotloom

## Stato

**Superato da [ADR 0007](0007-remove-opencut.md)** (2026-08-01): l'amalgama OpenCut è stata
rimossa. Il prodotto è la dashboard Shotloom (montaggio AI + crop + sottotitoli con stile +
export); l'editor manuale su canvas non è core. Sotto: contesto storico.

~~Accettato (2026-07-27) · rivisto 2026-07-27: runtime editor = `apps/studio`~~

## Contesto

OpenCut classic (MIT) = editor manuale CapCut-like completo (timeline, effects, masks, keyframes, …).  
Shotloom = pipeline automatica multicam + export social.  
Imitare OpenCut in Vite ≠ port. Obiettivo: **codice OpenCut** + **pipeline Shotloom**, zero perdite.

## Decisione

1. **Editor runtime = [`apps/studio`](../../apps/studio)** — fork OpenCut classic (Next/Bun + `opencut-wasm`). Feature OpenCut = codice upstream, non scimmiottata CSS.
2. **Adattamento = bridge** (`packages/shotloom-bridge` + `apps/studio/src/shotloom/`) verso API Shotloom `/v1/*` (timeline, jobs, artifacts, settings, export).
3. **[`apps/web`](../../apps/web)** = home / bootstrap (token, lista/crea progetti, ingest opzionale) → apre studio con `shotloom_project_id` + token. Non è il target del port OpenCut.
4. `third_party/opencut-classic` = sorgente/riferimento per sync upstream.
5. Matrice: [`docs/opencut-shotloom-feature-matrix.md`](../opencut-shotloom-feature-matrix.md).
6. Attribution MIT OpenCut in README / `apps/studio/SHOTLOOM.md`.

## Dev

- API: `127.0.0.1:8765` — studio fa proxy `/v1` → API in `next.config.ts`.
- Studio: `cd apps/studio && bun install && bun run dev` (tipicamente `:3000`).
- Home: build Vite servita dall’API, o `apps/web` dev con `VITE_SHOTLOOM_STUDIO_URL`.

## Conseguenze

- Stack editor = Next/Bun (come OpenCut); pipeline resta FastAPI.
- Stub solo dove OpenCut upstream era già “coming soon”.
- Niente nuove feature “OpenCut-like” nell’editor Vite.
