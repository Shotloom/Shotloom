# vibeissue-guardrails: 0.2.0
"""Controllo sintassi di tutti i .py del progetto, senza scrivere __pycache__.
Usato da detect.py al posto di compileall (niente regex da quotare nella shell)."""
import os
import sys

SKIP = {".venv", "venv", "node_modules", ".git", "build", "dist", "_site",
        "site-packages", "__pycache__", ".tox", ".mypy_cache", ".pytest_cache"}

root = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
errors = 0
for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = [d for d in dirnames if d not in SKIP]
    for name in filenames:
        if not name.endswith(".py"):
            continue
        path = os.path.join(dirpath, name)
        try:
            with open(path, "rb") as f:
                compile(f.read(), path, "exec", dont_inherit=True)
        except SyntaxError as e:
            errors += 1
            rel = os.path.relpath(path, root)
            print(f"{rel}:{e.lineno}: SyntaxError: {e.msg}", file=sys.stderr)
        except (OSError, ValueError) as e:
            errors += 1
            print(f"{os.path.relpath(path, root)}: {e}", file=sys.stderr)
sys.exit(1 if errors else 0)
