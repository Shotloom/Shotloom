# vibeissue-guardrails: 0.2.0
"""PreToolUse su Bash: blocca comandi distruttivi o che aggirano i guardrail."""
from common import block, load_conf, read_input

cmd = ((read_input().get("tool_input") or {}).get("command") or "")
low = cmd.lower()
for pat in load_conf().get("blocked_bash", []):
    if pat.lower() in low:
        block(f"BLOCCATO: il comando contiene '{pat}', che non e' consentito. "
              "Usa gli strumenti Edit/Write per modificare file. "
              "Se ti serve davvero (es. nuova dipendenza), fermati e chiedilo all'utente.")
