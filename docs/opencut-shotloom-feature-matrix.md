# Matrice feature — OpenCut × Shotloom (zero perdite)

**Obiettivo:** UI/UX editor = OpenCut classic **completo** (codice in `apps/studio`); prodotto automatico = Shotloom **completo** (bridge API).

Riferimento: `third_party/opencut-classic`  
**Target runtime editor:** `apps/studio` (fork OpenCut)  
**Home / bootstrap:** `apps/web` (Vite)

Stato: `TODO` | `IN_PROGRESS` | `DONE` | `N/A-upstream-stub`

---

## A — OpenCut (codice in `apps/studio`)

| Area | Feature | Upstream | Shotloom studio |
|------|---------|----------|-----------------|
| Assets | Media upload/drag/paste/grid | Implemented | DONE (OpenCut + proxy Shotloom via bridge) |
| Assets | Sounds (SFX search/save) | Implemented | DONE (codice OpenCut) |
| Assets | Songs search | Stub upstream | N/A-upstream-stub |
| Assets | Text | Implemented | DONE (codice OpenCut) |
| Assets | Stickers flags/shapes | Implemented | DONE (codice OpenCut) |
| Assets | Stickers logos | Stub upstream | N/A-upstream-stub |
| Assets | Effects (Blur+) | Implemented | DONE (codice OpenCut) |
| Assets | Transitions | Stub upstream | N/A-upstream-stub |
| Assets | Captions (OC transcription) | Implemented | DONE (OC + pannello Shotloom captions) |
| Assets | Adjustment | Stub upstream | N/A-upstream-stub |
| Assets | Settings (fps/aspect/bg) | Implemented | DONE (OC + pannello Shotloom settings) |
| Timeline | Multi-track, mute/hide, snap, ripple | Implemented | DONE (codice OpenCut) |
| Timeline | Masks + bookmarks | Implemented | DONE (codice OpenCut) |
| Timeline | Split/trim/move/delete/duplicate/clipboard | Implemented | DONE (codice OpenCut) |
| Timeline | Keyframes + graph editor | Implemented | DONE (codice OpenCut) |
| Timeline | Freeze frame | Stub upstream | N/A-upstream-stub |
| Timeline | Undo / redo | Implemented | DONE (codice OpenCut) |
| Timeline | Snap magnet | Implemented | DONE (codice OpenCut) |
| Properties | Transform/blend/audio/speed/masks/effects/text/graphic | Implemented | DONE (codice OpenCut) |
| Preview | Canvas, handles, play/seek, zoom, fullscreen, snapshot | Implemented | DONE (codice OpenCut) |
| Export | Client export MP4/WebM | Implemented | DONE (OpenCut client + export server Shotloom) |
| Project | Local projects, scenes, undo/redo, shortcuts | Implemented | DONE (OpenCut + link Shotloom project) |
| Infra | Auth/cloud OC | Infra only | N/A (token Shotloom) |

---

## B — Shotloom (bridge in studio + home web)

| Area | Feature | Stato bridge |
|------|---------|--------------|
| Auth | Token / session-token / WS token | IN_PROGRESS (home + launch studio) |
| Home | Create by name, list, recents | DONE (`apps/web`) |
| Pipeline | Analizza e monta (sync→asr→scores→build_edit) | IN_PROGRESS (header studio) |
| Pipeline | Passi singoli + VLM gated | TODO (studio) |
| Jobs | Queue + WS progress + JobLog | IN_PROGRESS |
| Platforms | YT/TikTok/IG/FB hub + profili | IN_PROGRESS (header hub) |
| Preview | Sorgente vs Montaggio (export + rough proxy) | DONE via OpenCut preview + proxy media |
| Settings | lang/audio/rhythm/roles/durations/branding/subs | IN_PROGRESS (pannello bridge) |
| Captions | burn/sidecar/translate/caption AI | IN_PROGRESS (pannello bridge) |
| Timeline | Locks, swap cam, Salva override, reset | IN_PROGRESS (mapper + Salva) |
| Export | Server export + download MP4/SRT/caption | IN_PROGRESS (header) |
| Ingest | Upload multicam max 3, proxies | DONE (`apps/web` home flow) |
| API | Tutta la surface `/v1/*` | DONE (server) |

---

## C — Strategia integrazione

1. **Editor = `apps/studio`** (codice OpenCut) + bridge Shotloom.
2. **Home = `apps/web`** apre studio con `shotloom_project_id` + token.
3. Mapper: Shotloom `Timeline` ↔ scena OpenCut (`packages/shotloom-bridge`).
4. Acceptance: A = feature OpenCut nel fork; B = azioni Shotloom usabili da studio.

Issue: **#44** · mappa **#45** · ADR 0006.
