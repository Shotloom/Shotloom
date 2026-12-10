# vibeissue-guardrails: 0.2.0
"""Stop: l'agente non puo' dichiarare finito il lavoro finche':
- i comandi di verifica passano (test, lint, build)
- il diff resta entro i limiti
- tutti i file toccati sono nel piano
- tutti i criteri di accettazione del piano sono spuntati [x]"""
import os
import re
import subprocess
import sys

from detect import verify_commands
from common import (ATTEMPTS, ROOT, block, changes, load_conf, match_any,
                    plan_files, plan_text, read_input, section)

# `vibeissue guardrails check` (CI / pre-push): esegue sempre i comandi di verifica,
# controlla piano e diff solo se ci sono modifiche, non tocca il contatore tentativi.
CHECK_MODE = bool(os.environ.get("VIBEISSUE_GUARDRAILS_CHECK"))

read_input()
conf = load_conf()
files, lines = changes()

if not files and not CHECK_MODE:  # nessuna modifica al codice: niente da verificare
    raise SystemExit(0)

problems = []
text = plan_text() or ""

if not files:
    pass
elif not text:
    problems.append("Ci sono modifiche ma manca .vibeissue/PLAN.md.")
else:
    allowed = plan_files(text) + conf.get("always_allowed", [])
    extra = [f for f in files if not match_any(f, allowed)]
    if extra:
        problems.append("File modificati fuori dal piano: " + ", ".join(extra)
                        + ". Ripristinali o giustificali nel piano.")
    crit = section(text, "criteria")
    if not re.search(r"-\s*\[[ xX]\]", crit):
        problems.append("La sezione '## Criteri di accettazione' (## Acceptance criteria) non ha checkbox.")
    elif re.search(r"-\s*\[ \]", crit):
        problems.append("Ci sono criteri di accettazione non spuntati. Soddisfali e spuntali con [x] "
                        "solo dopo averli verificati davvero.")

if lines > conf.get("max_changed_lines", 400):
    problems.append(f"Diff troppo grande: {lines} righe (max {conf['max_changed_lines']}). "
                    "Riduci il cambiamento al minimo necessario per l'issue.")
if len(files) > conf.get("max_changed_files", 12):
    problems.append(f"Troppi file toccati: {len(files)} (max {conf['max_changed_files']}).")

cmds, _notes = verify_commands(conf, ROOT)
for cmd in cmds:
    r = subprocess.run(cmd, shell=True, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        out = (r.stdout + "\n" + r.stderr).strip()[-2500:]
        problems.append(f"Verifica fallita: `{cmd}` (exit {r.returncode})\n{out}")

if CHECK_MODE:
    if problems:
        print("Guardrails check FALLITO:\n- " + "\n- ".join(problems), file=sys.stderr)
    raise SystemExit(1 if problems else 0)

if not problems:
    if os.path.exists(ATTEMPTS):
        os.remove(ATTEMPTS)
    raise SystemExit(0)

n = 1
if os.path.exists(ATTEMPTS):
    try:
        n = int(open(ATTEMPTS).read().strip() or 0) + 1
    except ValueError:
        n = 1
os.makedirs(os.path.dirname(ATTEMPTS), exist_ok=True)
with open(ATTEMPTS, "w") as f:
    f.write(str(n))

limit = conf.get("max_verify_attempts", 4)
if n > limit:
    # Evita loop infiniti: lascia fermare l'agente, ma marcato come BLOCCATO.
    os.remove(ATTEMPTS)
    print(f"GUARDRAIL: {limit} tentativi falliti. Lavoro NON completato. "
          "Scrivi in PLAN.md una sezione '## Bloccato' con il motivo e fermati.")
    raise SystemExit(0)

block(f"NON HAI FINITO (tentativo {n}/{limit}). Problemi:\n- " + "\n- ".join(problems)
      + "\nCorreggi e riprova. Non modificare i test per farli passare a meno che il piano lo preveda. "
      "Se l'errore deriva da un tuo sbaglio ricorrente, aggiungi una riga a LESSONS.md.")
