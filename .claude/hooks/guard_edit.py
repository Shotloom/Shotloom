# vibeissue-guardrails: 0.2.0
"""PreToolUse su Edit/Write/MultiEdit/NotebookEdit.
1) Niente modifiche senza piano.  2) Solo i file dichiarati nel piano.  3) Mai i file protetti."""
from common import (block, load_conf, match_any, plan_files, plan_text,
                    read_input, rel, section)

data = read_input()
ti = data.get("tool_input", {}) or {}
path = rel(ti.get("file_path") or ti.get("notebook_path") or "")
if not path:
    raise SystemExit(0)

conf = load_conf()

if match_any(path, conf.get("protected", [])):
    block(f"BLOCCATO: '{path}' e' protetto. Non puoi modificare guardrail, hook, segreti o .git. "
          "Se pensi sia necessario, fermati e chiedilo all'utente.")

if match_any(path, conf.get("always_allowed", [])):
    raise SystemExit(0)

text = plan_text()
if text is None:
    block("BLOCCATO: nessun piano. Prima di toccare il codice scrivi .vibeissue/PLAN.md "
          "usando .claude/task/PLAN.template.md (obiettivo, file, criteri di accettazione). "
          "Poi riprova.")

goal = section(text, "goal")
if "TODO" in goal or not goal.strip():
    block("BLOCCATO / BLOCKED: la sezione '## Obiettivo' (## Goal) del piano e' vuota o incompleta. "
          "Compilala prima.")

allowed = plan_files(text)
if not allowed:
    block("BLOCCATO: la sezione '## File' (## Files) del piano e' vuota. Elenca i file che modificherai.")

if not match_any(path, allowed):
    block(f"BLOCCATO: '{path}' non e' nel piano. File consentiti: {', '.join(allowed)}. "
          "Se serve davvero, aggiungilo a '## File' del piano spiegando perche' nella sezione "
          "'## Note', poi riprova. Non allargare il compito oltre l'issue.")
