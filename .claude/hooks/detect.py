# vibeissue-guardrails: 0.2.0
"""Rileva automaticamente i comandi di verifica in base al tipo di progetto.
Eseguilo a mano per vedere cosa ha trovato:  python .claude/hooks/detect.py"""
import glob
import json
import os
import shutil
import sys



def _exists(root, *names):
    return any(os.path.exists(os.path.join(root, n)) for n in names)


def _has_python_tests(root):
    pats = ["tests/**/*.py", "test/**/*.py", "**/test_*.py", "**/*_test.py"]
    for p in pats:
        for f in glob.glob(os.path.join(root, p), recursive=True):
            if not any(x in f for x in ("node_modules", ".venv", "site-packages")):
                return True
    return False


def _py_has_module(mod):
    import importlib.util
    return importlib.util.find_spec(mod) is not None


def _node_runner(root):
    if _exists(root, "pnpm-lock.yaml") and shutil.which("pnpm"):
        return "pnpm run"
    if _exists(root, "yarn.lock") and shutil.which("yarn"):
        return "yarn"
    return "npm run"


def detect(root):
    cmds, notes = [], []
    py = f'"{sys.executable}"'

    # Python
    py_files = [f for f in glob.glob(os.path.join(root, "**/*.py"), recursive=True)
                if not any(x in f for x in ("node_modules", ".venv", "venv", "site-packages", ".claude"))]
    if py_files or _exists(root, "pyproject.toml", "setup.py", "requirements.txt"):
        here = os.path.dirname(os.path.abspath(__file__))
        cmds.append(f'{py} -B "{os.path.join(here, "pysyntax.py")}" .')
        if _has_python_tests(root):
            if _py_has_module("pytest"):
                cmds.append(f"{py} -m pytest -q")
            else:
                cmds.append(f"{py} -m unittest discover -q")
        else:
            notes.append("Python: nessun test trovato, controllo solo la sintassi.")
        cfg = ""
        if _exists(root, "pyproject.toml"):
            cfg = open(os.path.join(root, "pyproject.toml"), encoding="utf-8", errors="ignore").read()
        if (_exists(root, "ruff.toml", ".ruff.toml") or "[tool.ruff" in cfg) and shutil.which("ruff"):
            cmds.append("ruff check .")

    # Node / frontend
    pkg = os.path.join(root, "package.json")
    if os.path.exists(pkg):
        try:
            scripts = json.load(open(pkg, encoding="utf-8")).get("scripts", {})
        except Exception:
            scripts = {}
        run = _node_runner(root)
        for s in ("lint", "typecheck", "type-check", "check", "test", "build"):
            v = scripts.get(s, "")
            if v and "no test specified" not in v and "--watch" not in v:
                if s == "test" and ("vitest" in v and "run" not in v):
                    cmds.append(f"{run} test -- --run")
                else:
                    cmds.append(f"{run} {s}")
        if not scripts:
            notes.append("Node: package.json senza script di test/lint/build.")

    # Jekyll
    if _exists(root, "_config.yml") and (_exists(root, "Gemfile") or shutil.which("jekyll")):
        cmds.append("bundle exec jekyll build --quiet" if _exists(root, "Gemfile") else "jekyll build --quiet")

    # Altri linguaggi
    if _exists(root, "go.mod"):
        cmds += ["go vet ./...", "go test ./..."]
    if _exists(root, "Cargo.toml"):
        cmds += ["cargo check -q", "cargo test -q"]
    if glob.glob(os.path.join(root, "*.sln")) or glob.glob(os.path.join(root, "*.csproj")):
        cmds += ["dotnet build -nologo -v q", "dotnet test -nologo -v q"]
    if _exists(root, "composer.json"):
        try:
            if "test" in json.load(open(os.path.join(root, "composer.json"))).get("scripts", {}):
                cmds.append("composer test")
        except Exception:
            pass

    # Tieni solo comandi il cui programma esiste davvero
    final = []
    for c in cmds:
        exe = c.split()[0].strip('"')
        if os.path.isabs(exe) or shutil.which(exe):
            final.append(c)
        else:
            notes.append(f"'{exe}' non installato: salto `{c}`.")
    if not final:
        notes.append("Nessun comando di verifica trovato: verranno controllati solo piano e diff.")
    return final, notes


def verify_commands(conf, root):
    v = conf.get("verify_commands", "auto")
    if v == "auto" or not v:
        return detect(root)
    return v, []


if __name__ == "__main__":
    root = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    c, n = detect(root)
    print("Comandi di verifica rilevati:")
    for x in c:
        print("  ", x)
    for x in n:
        print("Nota:", x)
