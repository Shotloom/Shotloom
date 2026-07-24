# services/edit

Motore di montaggio (Fase 5): regole + profili piattaforma → timeline Shotloom JSON + OTIO.

## Cosa fa

Legge `analysis/sync.json` + `analysis/shot_scores.json` e produce, per ogni piattaforma:

- `timeline/edit_<platform>.json` — schema `timeline` (track program + ref cam + audio mix); ogni clip AI ha `reason` ispezionabile (NFR7)
- `timeline/edit_<platform>.otio` — interchange/debug (timebase ms)

## Regole v1 (`timeline.py`)

- Tagli solo su confini di bucket (1s); cam scelta = `recommended_camera_id`
- Hold minimo per piattaforma (YouTube 3s, TikTok/IG 1.5s, FB 2.5s) + tetto tagli/min
- Hook shorts: salta l'intro debole (composite &lt; 0.3) fino a 5s
- Offset sync applicati (`t_cam = t_ref - offset`); se la cam non era attiva → fallback ref con reason
- Profili in `profiles.py` (fonte unica anche per l'export Fase 6)

## CLI

```bash
shotloom edit build <project_dir> [--platforms youtube,tiktok]
```
