# Profili export v1

| Piattaforma | Aspect | Risoluzione | Container | Video | Audio |
|-------------|--------|-------------|-----------|-------|-------|
| YouTube | 16:9 | 1920×1080 | MP4 | H.264 | AAC |
| TikTok | 9:16 | 1080×1920 | MP4 | H.264 | AAC |
| Instagram Reels | 9:16 | 1080×1920 | MP4 | H.264 | AAC |
| Facebook | 16:9 | 1920×1080 | MP4 | H.264 | AAC |

## Ritmo / editing (linee guida)

- **YouTube:** hold più lunghi, meno tagli nervosi
- **TikTok / IG:** hook nei primi 3s, tagli più frequenti, crop smart
- **Facebook:** intermedio

## Durata / teaser per piattaforma (#30)

Ogni piattaforma può avere una **durata diversa**: TikTok/Reels vogliono un
teaser corto del girato, non l'intero video come YouTube. Config per piattaforma
in `project.settings.durations` (persistita via `PATCH /v1/projects/{id}/settings`):

| `mode` | Effetto |
|--------|---------|
| `full` *(default)* | tutto il girato montato |
| `target` | montaggio ridotto entro `target_ms` (es. 60000) |
| `highlight` | come `target`, con i momenti migliori (v1: stessa selezione a punteggio) |

La selezione tiene l'**hook** (apertura forte) più i segmenti a punteggio più alto
(speech/qualità) finché sta nel target, in ordine cronologico; l'ultimo segmento è
rifilato per centrare la durata. Ogni clip porta un `reason` con «teaser <score>».
L'audio del teaser è tagliato per segmento (l'audio continuo non combacerebbe coi
salti). I sottotitoli sono riallineati alla timeline accorciata in export (#3).

## Crop 9:16 smart (#19)

L'export verticale (TikTok/IG) non fa più un center-crop fisso: per ogni clip del
programma rileva il **volto** con OpenCV (Haar cascade, 100% locale, CPU, nessun
modello da scaricare) su qualche frame campionato e centra il crop verticale sulla
persona. Se non trova volti (o il video non apre) torna al **centro** → identico a
prima, nessuna regressione. Il crop resta sempre dentro il frame. Intro/outro e il
formato 16:9 non sono toccati.

## Intro / outro (sigla di canale) — #17

Sigla fissa **per piattaforma** (YouTube, TikTok, IG, Facebook possono averne di
diverse). Config in `project.settings.branding` (persistita via `PATCH /v1/projects/{id}/settings`):

```json
{ "branding": { "youtube": { "intro": "branding/intro-yt.mp4", "outro": "branding/outro.mp4" } } }
```

- Path **relativi al progetto**; un valore assente/mancante = nessuna sigla.
- In export: `intro + programma + outro`, ognuno portato alla geometria della
  piattaforma (scale/pad o crop). L'intro/outro è concatenato **dopo** l'eventuale
  burn-in dei sottotitoli → la sigla non viene sottotitolata e i tempi restano corretti.
- Audio della sigla normalizzato a 48k/stereo; se il file è muto viene inserito silenzio.
- **Override per singolo render**: `POST /export {"branding": false}` salta la sigla
  senza toccare i default del canale.
- Senza intro/outro configurati il comportamento è invariato (nessuna regressione).

## Encoding

- Default: **libx264 + AAC** (CPU, identico ovunque).
- Opzionale: **NVENC** (Linux/Windows con GPU, via `compose.gpu.yml`) come flag di preset.
- **VideoToolbox** disponibile solo sul runner nativo macOS (non in Docker) — post-v1.
- **Loudness:** normalizzazione a **-14 LUFS** in export (da confermare sui preset in Fase 6).

## Sottotitoli (#3)

Tre modalità per export (`subtitles_mode`, anche nei settings del progetto):

| Modalità | Effetto |
|----------|---------|
| `off` | nessun sottotitolo (né file né overlay) |
| `sidecar` *(default)* | file `.srt` accanto all’MP4 (upload YouTube, soft-sub) |
| `burn` | testo **stampato nel video** (filtro `subtitles`), con safe area per formato — consigliato per gli shorts |

### Lingua parlato ≠ lingua sottotitoli (traduzione locale)

- L’ASR trascrive nella **lingua del parlato** (`analysis/transcript.srt`).
- Se scegli una **lingua sottotitoli** diversa, lo step `subtitles` traduce in locale
  con lo stesso LLM delle caption (extra `llm`) e scrive `analysis/subtitles.srt`.
- L’export usa `subtitles.srt` se presente, altrimenti `transcript.srt`.
- Nessuna traduzione (né modello) se la lingua sottotitoli coincide col parlato.

Esempi: audio `en` → sottotitoli `it` (canale IT, ospite EN); audio `it` → `en`
(audience internazionale); `en` → `en` (solo trascrizione). Tutto 100% locale.

## Note

Bitrate esatti e preset FFmpeg si fissano in `services/media` quando si implementa l’export; aggiornare questa tabella di conseguenza.
