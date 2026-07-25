import paramiko
import time

host = "167.233.212.45"
password = "ShotloomTest2026!a"

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(
    host,
    username="root",
    password=password,
    timeout=30,
    allow_agent=False,
    look_for_keys=False,
)

script = r"""
echo '===== VLM JOB JSON ====='
docker compose -f /opt/Shotloom/deploy/compose.yml exec -T api python - <<'PY'
import json, pathlib, time
p = pathlib.Path('/projects/obama-demo/jobs/327dff23-1903-4fac-96c3-1f9d57033726.json')
print(p.read_text())
print('--- processes ---')
PY
docker compose -f /opt/Shotloom/deploy/compose.yml exec -T api sh -c 'ps aux | head -40; echo ---; ls -la /models 2>/dev/null | head -30; echo ---; printenv | grep -i SHOTLOOM | sort'

echo '===== RECENT API LOGS (vlm/error/traceback) ====='
docker compose -f /opt/Shotloom/deploy/compose.yml logs --tail 400 api 2>&1 | grep -iE 'vlm|llama|error|traceback|analyze_vlm|OOM|killed|mmproj|gguf|CUDA|whisper' || true

echo '===== LAST 80 LOG LINES ====='
docker compose -f /opt/Shotloom/deploy/compose.yml logs --tail 80 api 2>&1

echo '===== DOCKER STATS SNAPSHOT ====='
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}' 2>&1 | head -10
"""

stdin, stdout, stderr = c.exec_command(script, timeout=120)
print(stdout.read().decode("utf-8", "replace"))
err = stderr.read().decode("utf-8", "replace")
if err.strip():
    print("STDERR:", err[-2500:])
c.close()
