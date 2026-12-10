# vibeissue-guardrails: 0.2.0
"""Funzioni condivise dagli hook. Solo libreria standard."""
import fnmatch
import json
import os
import re
import subprocess
import sys

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
# Piano e contatore stanno fuori da .claude/: Claude Code tratta .claude/ come
# zona sensibile e chiederebbe un permesso a ogni scrittura del piano.
WORK = os.path.join(ROOT, ".vibeissue")
PLAN = os.path.join(WORK, "PLAN.md")
CONF = os.path.join(ROOT, ".claude", "guardrails.json")
ATTEMPTS = os.path.join(WORK, ".attempts")


def load_conf():
    with open(CONF, encoding="utf-8") as f:
        return json.load(f)


def read_input():
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def block(msg):
    """Exit 2 = Claude Code blocca l'azione e mostra il messaggio all'agente."""
    print(msg, file=sys.stderr)
    sys.exit(2)


def rel(path):
    if not path:
        return ""
    p = os.path.abspath(os.path.join(ROOT, path))
    r = os.path.relpath(p, ROOT)
    return r.replace("\\", "/")


def match_any(path, patterns):
    for pat in patterns:
        pat = pat.strip().strip("`").replace("\\", "/")
        if not pat:
            continue
        if path == pat or fnmatch.fnmatch(path, pat):
            return True
        if pat.startswith("**/") and ("/" + path).find("/" + pat[3:].rstrip("*").rstrip("/") + "/") >= 0:
            return True
        if pat.endswith("/**") and path.startswith(pat[:-3] + "/"):
            return True
        if pat.endswith("/") and path.startswith(pat):
            return True
    return False


def plan_text():
    if not os.path.exists(PLAN):
        return None
    with open(PLAN, encoding="utf-8") as f:
        return f.read()


# Nomi di sezione accettati (IT / EN)
SECTIONS = {
    "goal": ("Obiettivo", "Goal"),
    "files": ("File", "Files"),
    "criteria": ("Criteri di accettazione", "Acceptance criteria"),
}


def section(text, name):
    """Contenuto della sezione '## <name>' del piano. name: chiave di SECTIONS o titolo."""
    names = SECTIONS.get(name, (name,))
    alt = "|".join(re.escape(n) for n in names)
    m = re.search(r"^##\s+(?:" + alt + r")\s*$(.*?)(?=^##\s|\Z)",
                  text, re.M | re.S | re.I)
    return m.group(1) if m else ""


def plan_files(text):
    files = []
    for line in section(text, "files").splitlines():
        line = line.strip()
        if line.startswith(("-", "*")):
            item = line[1:].strip().split()[0] if line[1:].strip() else ""
            item = item.strip("`")
            if item:
                files.append(item)
    return files


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return r.stdout


def changes():
    """(file modificati, righe cambiate) rispetto all'ultimo commit, inclusi i file nuovi."""
    files, lines = set(), 0
    for row in git("diff", "HEAD", "--numstat").splitlines():
        parts = row.split("\t")
        if len(parts) == 3:
            a, d, f = parts
            files.add(f)
            lines += (int(a) if a.isdigit() else 0) + (int(d) if d.isdigit() else 0)
    for f in git("ls-files", "--others", "--exclude-standard").splitlines():
        files.add(f)
        try:
            with open(os.path.join(ROOT, f), encoding="utf-8", errors="ignore") as fh:
                lines += sum(1 for _ in fh)
        except OSError:
            pass
    ignore = [".vibeissue/**", "**/__pycache__/**", "__pycache__/**", "*.pyc"]
    ignore += load_conf().get("ignore_changes", [])
    files = {f for f in files if not match_any(f, ignore)}
    return sorted(files), lines
