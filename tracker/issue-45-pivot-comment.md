## Aggiornamento architettura (2026-07-28) — leggere prima di Fase 1/4

**Decisione operativa** (ADR 0006 rivisto): il port OpenCut **non** è più “copiare UI in `apps/web` (Vite)”.

| Cosa | Dove |
|------|------|
| Editor runtime (codice OpenCut completo) | **`apps/studio`** (fork OpenCut classic, Next/Bun + `opencut-wasm`) |
| Bridge Shotloom ↔ API `/v1/*` | **`packages/shotloom-bridge`** + **`apps/studio/src/shotloom/`** |
| Home / ingest / bootstrap | **`apps/web`** → pulsante **OpenCut** → `/shotloom/launch?shotloom_project_id=…&token=…` |
| Riferimento upstream | `third_party/opencut-classic` (MIT) |
| Matrice feature + stato | `docs/opencut-shotloom-feature-matrix.md` |
| ADR | `docs/decisions/0006-opencut-first-editor.md` |

### Implicazioni per questa mappa (#45)

- **Fase 1** “shell OpenCut”: deliverable = **studio** usabile + home che apre studio; **non** ampliare la scimmiottata CSS/refine in `apps/web` editor.
- **Fase 4** “toolset OpenCut completo”: = **già nel fork** `apps/studio`; lavoro = bridge + non regressione Shotloom (sezione B matrice), non riscrivere effetti in Vite.
- **#5 / #7 / #16** (NLE su Vite): trattare come superseded/parziale dove assorbiti da studio; chiudere con link a questa nota quando ok.

### Bridge — cosa deve funzionare (acceptance tecnica)

1. `GET/PUT /v1/projects/{id}/timeline/{platform}` ↔ scena OpenCut (mapper in bridge).
2. Proxy cam → media bin studio (`artifacts/proxy/{cam}.mp4`).
3. Header studio: piattaforma, **Analizza e monta**, **Carica**, **Salva override**, **Esporta** server (+ WS jobs su host API, non solo rewrite HTTP).
4. Pannelli Shotloom sotto tab Settings/Captions in studio.
5. Smoke manuale: create/import → Analizza → timeline in OpenCut → trim/lock → Salva → MP4 export.

### Dev locale

- API: `127.0.0.1:8765` (`scripts/bootstrap.ps1` / compose).
- Studio: `cd apps/studio && bun install && bun run dev` (`:3000`); proxy `/v1` in `next.config.ts`; `NEXT_PUBLIC_SHOTLOOM_WS_HOST=127.0.0.1:8765`.
- **Non** usare tunnel SSH come E2E standard (#39).

### Stato al 2026-07-28

Bridge e mapper **in repo**; E2E browser **non** certificato (dipendenze studio / SSL npm su alcuni ambienti). VPS solo dopo smoke locale + #39.

Refs #44 · ADR 0006
