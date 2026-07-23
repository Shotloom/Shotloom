# ADR 0001 — Monorepo a servizi

## Stato

Accettato (2026-07-23)

## Contesto

Shotloom combina UI desktop, FFmpeg, ASR/VLM e motore di edit. Un unico folder piatto diventa sporco in fretta.

## Decisione

Monorepo con:

- `apps/desktop` — UI
- `services/{api,media,analysis,edit}` — backend per dominio
- `packages/{schemas,shared}` — contratti e util
- `docs`, `fixtures`, `scripts` — supporto

## Conseguenze

- Confini chiari; onboarding più semplice
- Un po’ più di boilerplate iniziale
- Vietato mettere logica ML o FFmpeg nella UI
