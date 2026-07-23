# apps/web

UI Shotloom: **React + TypeScript + Vite**, web app locale servita da `services/api` su `127.0.0.1` (ADR 0003).

## Responsabilità

- Timeline editor, preview proxy (`<video>` H.264), import progetto
- Progress job via WebSocket
- Override cut AI e trigger export

## Non mettere qui

- Logica FFmpeg, ASR, VLM, scoring
- Regole di montaggio

Quella logica vive in `services/*`. L’UI parla solo con `services/api` via HTTP/WS, senza sapere se il backend gira in Docker o nativo.

## Stato

Scaffold da creare (Sprint 5). Post-v1: wrapper Electron opzionale attorno a questa stessa app.
