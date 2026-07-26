# 0005 — Single-cam: viewport virtuali via transform-on-clip

## Stato
Accettata (#18, Fase 1–2).

## Contesto
Molti creator hanno **un solo video** (smartphone, camera fissa) ma vogliono un
montaggio dinamico: cambi di inquadratura, wide↔close. Non vogliamo biforcare il
prodotto in «app multicam» vs «app single»: stesso editor / timeline / export.

Due strade per ottenere inquadrature diverse da un master:

- **A. Transform-on-clip** — ogni clip del program porta un `meta.crop` (rect
  normalizzato 0–1) applicato in export (`crop`+`scale`). Nessuna camera finta.
- **B. Virtual cameras** — materializzare i viewport come sorgenti derivate
  (proxy croppati) trattate come `camera_id` virtuali, riusando sync/score/edit.

## Decisione
**Fase A (transform-on-clip)** come base. Motivi:

- Cambia poco il modello: un solo campo opzionale `ClipMeta.crop`; multicam
  invariato (crop assente → comportamento identico → nessuna regressione).
- Niente proxy extra né falsi ingest; l'export applica il crop per clip senza
  input multipli.
- Il rough-cut engine resta unico: con `cameras.length == 1` sceglie *viewport*
  invece di *camera fisica*.

Fase B (virtual cameras) resta possibile in seguito se conviene a scoring/VLM
(sync trivial, offset 0), senza rompere questo contratto.

## Implementazione (v1)
- **Schema**: `ClipMeta.crop = {x,y,w,h}` normalizzato, nullable (`schema_version`
  timeline invariata, campo additivo).
- **Detect** (analysis/scores): `shotloom_media.smartcrop.build_face_track` scrive
  `analysis/faces.json` (box del volto per bucket) — riusa il face-detect Haar di
  #19. Girato solo quando `cameras.length == 1`.
- **Edit**: `_build_single_cam` alterna **wide** (full frame) e **close** (crop sul
  volto). Il close esiste **solo se c'è un volto** in quel blocco → niente zoom
  cieco a intervalli fissi. reason: `single: wide` / `single: close (volto)`.
- **Export**: `_viewport_geom` fa pre-crop del rect poi fit nel frame piattaforma.
  Il crop normalizzato `w==h` su un sorgente 16:9 resta 16:9 → nessuna barra su
  export 16:9.
- **Audio**: traccia unica dal master.

## Conseguenze
- ✅ Progetto con 1 video → rough cut con ≥2 inquadrature (wide + close) in export.
- ✅ Multicam 2–3 cam: zero regressione (crop assente).
- ⚠️ **9:16**: il close via `_viewport_geom` può fare letterbox (crop 16:9 dentro
  9:16). La *policy aspect* per formato (pillar/letterbox, o crop verticale sul
  viewport) è Fase 4.
- ⚠️ Ken Burns / zoom-pan **animati** tra i tagli sono Fase 3 (ora crop statico per
  clip). Il campo `crop` è già estendibile (es. `crop_end` per un'interpolazione).
- ⚠️ Preview del crop in UI (#13) è follow-up: oggi il crop si vede nell'export.
