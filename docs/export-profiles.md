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
