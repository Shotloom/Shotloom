# apps/web

UI Shotloom: **React + TypeScript + Vite**, web app locale servita da `services/api` su `127.0.0.1` (ADR 0003).

## Layout (NLE)

- **Topbar**: stepper guidato `Importa → Analizza → Monta → Esporta` con stato reale dagli artefatti del progetto
- **Colonna sinistra**: media bin (camere, import clip)
- **Centro**: preview proxy (aspect 16:9 / 9:16 segue la piattaforma) + bottoni pipeline con descrizione
- **Sotto**: timeline a track (Montaggio / Sorgente cam / Audio), clip colorate per cam, selezione
- **Colonna destra**: inspector clip (swap cam con offset sync, lock, reason AI), export + download, job log con progress via WebSocket

## Responsabilità

- Override cut AI → PUT timeline → riesporta senza rianalizzare
- Download export (MP4/SRT/caption) e preview via blob (l'<a>/<video> non mandano il Bearer token)

## Non mettere qui

- Logica FFmpeg, ASR, VLM, scoring
- Regole di montaggio

L'UI parla solo con `services/api` via HTTP/WS, senza sapere se il backend gira in Docker o nativo.

## Sviluppo

```bash
pnpm install                        # dalla root (workspace)
pnpm --filter @shotloom/web dev     # dev server :5173 con proxy → API :8765
pnpm --filter @shotloom/web build   # tsc strict + vite build → dist/ (servita dall'API)
```

## Stato

Redesign Fase 7 completato (layout NLE + onboarding guidato).  
Manca rispetto al MVP completo (PLAN sez. 12): **trim e split** con drag, multicam viewer.
