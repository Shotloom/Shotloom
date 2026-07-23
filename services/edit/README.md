# services/edit

Motore di montaggio e copywriting.

## Responsabilità

- Da `sync` + `transcript` + `shot_scores` → timeline per piattaforma
- Profili: YouTube, TikTok, Instagram, Facebook
- Generazione caption/titoli (LLM locale)
- Serializzazione OTIO / JSON timeline (`packages/schemas`)

## Non mettere qui

- Chiamate FFmpeg (delegare a `services/media`)
- UI

## Stato

CLI rough cut = Sprint 3–4; caption LLM = Sprint 6.
