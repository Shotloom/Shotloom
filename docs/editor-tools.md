# Tool editor — OpenCut base × obiettivo Shotloom

Riferimento tab OpenCut classic (`assets-panel-store` TAB_KEYS):
`media`, `sounds`, `text`, `stickers`, `effects`, `transitions`, `captions`, `adjustment`, `settings`.

## Inversione di priorità

| Ruolo | Tab | Comportamento Shotloom |
|-------|-----|------------------------|
| **Primario** | `media` | Camere / ingest multicam (non “stock footage CapCut”) |
| **Primario** | `captions` | Lingua sottotitoli, burn-in/sidecar, translate, caption AI |
| **Primario** | `settings` | Lingua ASR, audio mode, ritmo, ruoli cam, passi pipeline |
| **Secondario** | `effects`, `transitions`, `text`, `stickers`, `sounds`, `adjustment` | Raffinamento stile OpenCut — porting progressivo dal classic |

Ordine UI Shotloom (diverso da OpenCut):  
**media → captions → settings → effects → transitions → text → stickers → sounds → adjustment**.

Motivo: un reporter apre Media, lancia Analizza, sistema Captions/Settings piattaforma; effetti/sticker arrivano solo se è precisino.

## Cosa non copiare da OpenCut

- Auth cloud, DB progetto remoto, marketing site, onboarding consumer.
- “Editor-first”: in Shotloom la timeline è **output** della pipeline, non il punto di partenza.
- Cataloghi effetti/sound senza motore: meglio stub + attribution che griglia morta.

## Cosa preservare di Shotloom

- Pipeline locale Docker, token sessione, progetti per nome, export YT/TikTok/IG/FB, hub anteprime, override timeline con clip lock.

## Riferimento codice

- Specifica: questo file + ADR [0006](decisions/0006-opencut-first-editor.md)
- UI: `apps/web/src/editor/toolTabs.ts`, `apps/web/src/components/ToolsRail.tsx`
- Upstream: `third_party/opencut-classic` (fetch script)
