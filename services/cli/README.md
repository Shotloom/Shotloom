# services/cli

Entry point `shotloom`: aggrega i subcommand dei domini.  
Niente logica qui — solo wiring argparse verso `shotloom_media`, `shotloom_analysis`, …

```bash
shotloom media ingest <project_dir> <clip1> [clip2] [clip3]
shotloom analysis sync <project_dir> [--max-lag-s 10]
```
