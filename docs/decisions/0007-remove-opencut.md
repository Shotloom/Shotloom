# ADR 0007 — Rimozione dell'amalgama OpenCut

## Stato

Accettato (2026-08-01). Supera [ADR 0006](0006-opencut-first-editor.md).

## Contesto

L'ADR 0006 aveva scelto un editor manuale reale (fork OpenCut classic in `apps/studio`,
Next 16 + Bun + `opencut-wasm`) amalgamato con la pipeline Shotloom, condividendo la timeline.

Nel frattempo il valore del prodotto si è consolidato **nel backend + nella dashboard**
(`apps/web`, Vite):

- **Crop 9:16 sul volto** — calcolato in `build_edit` (face detection) e reso in export;
  l'anteprima della dashboard mostra l'MP4 esportato → anteprima == export.
- **Sottotitoli** — traccia nella timeline + **stile configurabile** (font, box/contorno per
  contrasto, colore, posizione) da un pannello nella dashboard, applicato in export.
- **Montaggio AI, tagli, timeline, export per piattaforma** — tutto nella dashboard/backend.

OpenCut serviva solo l'**editing manuale su canvas in tempo reale** (trascinare il crop,
spostare sottotitoli, stickers/effetti live). Per un prodotto **"l'AI monta, tu regoli i
parametri"** questo non è core, e costava carissimo:

- un intero secondo frontend (Next/Bun) con ~78 dipendenze npm quasi tutte inutili
  (radix, drizzle, better-auth, upstash, marble, freesound, …) + un secondo Docker image;
- praticamente **tutti** i problemi di deploy risolti a fatica erano OpenCut (workspace pnpm,
  font Google al build, prerender `opencut-wasm` su Bun, env stub a runtime, CORS, redirect
  landing, portabilità WS/host).

## Decisione

1. **Rimuovere `apps/studio` e `packages/shotloom-bridge`.**
2. Un solo frontend: la **dashboard Shotloom** (`apps/web`), servita dall'API.
3. Un solo runtime/Docker: **API + worker** (niente servizio `studio` in `compose.yml`).
4. La dashboard resta l'unico posto dove si monta, si sceglie lo stile dei sottotitoli e si esporta.

## Conseguenze

- **Meno complessità**: via un secondo frontend, un secondo image, la maggior parte delle
  dipendenze e degli hack di deploy. Un solo install "che contiene tutto" davvero semplice.
- **Si perde** l'editing manuale su canvas in tempo reale (non core; il crop è automatico via
  face detection, lo stile sottotitoli è configurabile, l'anteprima = export).
- Se in futuro servisse editing manuale fine, si valuterà un pannello dedicato **nella dashboard**
  (non un NLE completo esterno).
