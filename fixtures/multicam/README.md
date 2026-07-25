# fixtures/multicam

Clip demo multi-camera di **una persona reale che parla**, per debuggare la pipeline
completa (sync, ASR, scelta camera, export).

## Contenuto

- `cam_a.mp4` — camera "wide" **1280×720**, ripresa intera + parlato reale
- `cam_b.mp4` — camera "close" **854×480**, primo piano sul volto, **stesso parlato
  ritardato di 400 ms**
- `speech.wav` — parlato seme (usato solo dalla modalità sintetica di `make_demo.py`)
- `expected/` — golden `sync.json` / timeline con tolleranze

`cam_a`/`cam_b` sono **due angoli ricavati da un'unica ripresa reale** con
`scripts/make_demo.py --from <video>`, così hanno **contenuto e parlato veri**:
la scelta camera cambia davvero tra le due, e ASR/VAD lavorano su parole reali.

### Provenienza (per attribuzione)

La ripresa sorgente è un *Weekly Address* presidenziale USA — **pubblico dominio**
(opera del governo federale USA), via Wikimedia Commons. Le clip qui sono un ritaglio
di ~35 s ridimensionato in due inquadrature.

## Validato (parlato reale)

| Stage | Risultato |
|-------|-----------|
| sync | `cam_b: -400 ms` (confidence 0.998) |
| scores | scelta camera **alternata** (cam_a 24/35, cam_b 11/35 bucket) |
| asr (`--model base --language en`) | trascrizione inglese corretta |
| build + export | MP4 1080p ok |

## Come usarle

```bash
# rigenerarle da una TUA ripresa (persona che parla, con audio):
uv run python scripts/make_demo.py --from ripresa.mp4

# provarle:
shotloom media ingest <progetto> fixtures/multicam/cam_a.mp4 fixtures/multicam/cam_b.mp4
shotloom analysis sync <progetto>                 # → cam_b: -400 ms
shotloom analysis asr  <progetto> --language en   # lingua = quella del parlato!
# ...oppure trascina cam_a/cam_b nella Media bin del browser.
```

> ⚠️ **Lingua**: il progetto ha lingua default `it`. Se il parlato è in un'altra lingua,
> passa `--language <codice>` (o `auto`), altrimenti l'ASR trascrive foneticamente in
> italiano → risultato incomprensibile.

## Regole

- File piccoli (&lt; 50 MB totali) oppure Git LFS; non committare riprese personali lunghe
- Aggiornare questo README quando si aggiunge una fixture
