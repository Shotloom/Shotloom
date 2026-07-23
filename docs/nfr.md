# NFR — requisiti non funzionali (v1)

| ID | Requisito | Target |
|----|-----------|--------|
| NFR1 | Durata progetto | fino a 20 min × 3 cam |
| NFR2 | Sync tipico | &lt; 100 ms |
| NFR3 | Analisi leggera (sync+ASR+scores, senza VLM full) | ≤ 2× realtime con GPU opzionale; ≤ 6× realtime CPU-only (es. macOS in Docker) |
| NFR4 | Preview | proxy 720p nel browser, open &lt; 2s |
| NFR5 | Privacy | no upload cloud media di default; API solo `127.0.0.1` + token di sessione |
| NFR6 | Resume | job ripartibile; cache per hash; worker in subprocess isolati |
| NFR7 | Debug | `reason` su swap cam AI |
| NFR8 | Cross-platform | pipeline green in CI: Docker su Linux, path nativo su Windows/macOS |

Misurare su `fixtures/multicam` + un progetto reale in Fase 9, **per OS** (i target CPU-only vanno verificati su hardware Apple reale).
