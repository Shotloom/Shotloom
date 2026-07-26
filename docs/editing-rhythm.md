# Ritmo di montaggio & speaker_follow (#4)

Il ritmo dei tagli e la scelta camera sono configurabili in
`project.settings.edit_rhythm` (persistito via `PATCH /v1/projects/{id}/settings`).

## Preset (densità dei tagli)

Moltiplicano hold e densità del profilo piattaforma — niente hardcode 4×3.

| Preset | Hold | Tagli/min |
|--------|------|-----------|
| `platform_default` *(default)* | ×1.0 | ×1.0 |
| `calm` | ×1.6 | ×0.6 |
| `balanced` | ×1.0 | ×1.0 |
| `punchy` | ×0.6 | ×1.6 |

Override numerici opzionali: `min_hold_ms`, `max_hold_ms`, `max_cuts_per_min`.

## Strategia

- `score` *(default)* — comportamento attuale: sceglie la camera col punteggio
  migliore (sharpness/exposure/speech). **Nessuna regressione** senza `edit_rhythm`.
- `speaker_follow` — segue chi parla. Richiede i **ruoli camera** (sotto); se i ruoli
  non bastano, fa fallback a `score`.

## Ruoli camera (`Camera.edit_role`)

Assegnati via `PATCH /v1/projects/{id}/cameras` (`{ "cam_a": "speaker_a", ... }`):
`speaker_a`, `speaker_b`, `wide`, `other`.

## Layout multicam (`cam_layout`)

`auto` deduce dal set di ruoli:

- **`two_close`** (2 cam) — `speaker_a` + `speaker_b`. Programma → close di chi parla.
- **`two_close_plus_wide`** (3 cam) — + `wide` che inquadra entrambi. La wide **non**
  è usata come oracolo "chi parla" (energia mista): il VAD decide solo sulle due close.

### Regole speaker_follow (3-cam)

| Situazione | Cam | `reason` |
|------------|-----|----------|
| Parla solo A | close A | `speaker_follow: cam_a (energy …)` |
| Parla solo B | close B | `speaker_follow: cam_b (energy …)` |
| Entrambi parlano (overlap) | **wide** | `speaker_follow: wide_overlap` |
| Silenzio | **wide** | `speaker_follow: wide_silence` |
| Stesso speaker oltre `max_hold` | cutaway su **wide** (non l'altro close) | `speaker_follow: wide_variety` |

Anti-flicker: cambio speaker solo dopo `min_hold` + hysteresis (il nuovo parlante
deve reggere `min_hold`), non al primo frame di VAD. I clip bloccati dall'utente
(#25) sono rispettati.

## Limiti v1

- I ruoli vanno assegnati a mano (MVP UI). Il suggerimento automatico dei ruoli
  (wide = più volti/area) è un follow-up.
- Una sola wide con due persone **senza** close dedicate non fa magie: assegnare le
  close o restare su `score`.
- `music_beat` (tagli quantizzati sui beat con librosa) è una fase 2 / issue figlia:
  i beat potranno autorizzare un taglio solo se la regola speaker/wide lo consente.
