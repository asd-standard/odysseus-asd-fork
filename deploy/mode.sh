#!/usr/bin/env bash
# Switch the local Odysseus checkout between native `python app.py` and Docker.
#
# The two modes share ./data, so they must never run at the same time. This
# script stops the Odysseus container (leaving ChromaDB/SearXNG/ntfy running
# for native mode), rewrites upload paths, and swaps the host-specific .env
# values. Backups are written next to the files.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$REPO_ROOT/.env"
DATA_DIR="$REPO_ROOT/data"
UPLOADS_DIR="$DATA_DIR/uploads"
HOST_UPLOAD_ROOT="$UPLOADS_DIR"
MODE=""
RUN="no"
PYTHON_BIN="${ODYSSEUS_PYTHON:-}"

log()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
info() { printf '    %s\n' "$*"; }
warn() { printf '  [warn] %s\n' "$*" >&2; }
die()  { printf '  [error] %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
Usage:
  deploy/mode.sh native [--run]   Stop the Odysseus container, switch data/env
                                  to host paths, keep ChromaDB/SearXNG/ntfy up.
                                  --run starts `python app.py` afterwards.
  deploy/mode.sh docker           Switch data/env to container paths and start
                                  the full Docker stack.
  deploy/mode.sh status           Show the current mode and paths.

Only one mode may run at a time: both use ./data/app.db and port 7000.
EOF
}

compose() {
  ( cd "$REPO_ROOT" && docker compose "$@" )
}

docker_app_running() {
  local cid
  cid="$(compose ps -q odysseus 2>/dev/null | head -n1 || true)"
  [ -n "$cid" ] || return 1
  [ "$(docker inspect -f '{{.State.Running}}' "$cid" 2>/dev/null || echo false)" = "true" ]
}

port_line() {
  ss -ltnp 2>/dev/null | awk '$4 ~ /:7000$/ { print; exit }'
}

port_in_use() {
  [ -n "$(ss -ltn 2>/dev/null | awk '$4 ~ /:7000$/ { print; exit }')" ]
}

wait_port_free() {
  local i
  for i in $(seq 1 20); do
    port_in_use || return 0
    sleep 1
  done
  return 1
}

resolve_python() {
  if [ -n "$PYTHON_BIN" ]; then
    command -v "$PYTHON_BIN" >/dev/null 2>&1 || die "ODYSSEUS_PYTHON not found: $PYTHON_BIN"
    return
  fi
  if command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
  elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  else
    die "python/python3 not found; set ODYSSEUS_PYTHON to the app interpreter"
  fi
}

set_env_values() {
  local mode="$1"
  python3 - "$ENV_FILE" "$mode" <<'PY'
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

path = Path(sys.argv[1])
mode = sys.argv[2]
values = {
    "native": {
        "LLM_HOST": "localhost",
        "SEARXNG_INSTANCE": "http://localhost:8080",
    },
    "docker": {
        "LLM_HOST": "host.docker.internal",
        "SEARXNG_INSTANCE": "http://searxng:8080",
    },
}[mode]

if not path.is_file():
    raise SystemExit(f"missing {path}")

lines = path.read_text().splitlines()
out = []
seen = set()
changed = False
for line in lines:
    stripped = line.strip()
    key = stripped.split("=", 1)[0].strip() if "=" in stripped and not stripped.startswith("#") else None
    if key in values:
        if key in seen:
            changed = True
            continue
        replacement = f"{key}={values[key]}"
        if line != replacement:
            changed = True
        out.append(replacement)
        seen.add(key)
    else:
        out.append(line)
for key, value in values.items():
    if key not in seen:
        out.append(f"{key}={value}")
        changed = True

if not changed:
    print(f"    env: already {mode} ({', '.join(f'{k}={v}' for k, v in values.items())})")
    raise SystemExit(0)

backup = path.with_name(f".env.before-mode-{mode}-{datetime.now().strftime('%Y%m%d-%H%M%S')}")
shutil.copy2(path, backup)
os.chmod(backup, 0o600)
path.write_text("\n".join(out).rstrip() + "\n")
os.chmod(path, 0o600)
print(f"    env: {mode} ({', '.join(f'{k}={v}' for k, v in values.items())})")
print(f"    env backup: {backup}")
PY
}

rewrite_uploads() {
  local mode="$1"
  python3 - "$mode" "$HOST_UPLOAD_ROOT" "$UPLOADS_DIR" <<'PY'
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

mode, host_root, uploads_arg = sys.argv[1:4]
uploads_dir = Path(uploads_arg)
new_root = host_root if mode == "native" else "/app/data/uploads"
stamp = datetime.now().strftime("%Y%m%d-%H%M%S")

def rewrite(payload):
    changed = 0
    problems = []
    for key, entry in payload.items():
        if not isinstance(entry, dict):
            continue
        path = entry.get("path")
        if not isinstance(path, str) or not path:
            continue
        marker = "/uploads/"
        idx = path.find(marker)
        if idx == -1:
            problems.append(f"{key}: no /uploads/ marker in {path}")
            continue
        tail = path[idx + len(marker):]
        new_path = f"{new_root}/{tail}"
        if new_path != path:
            changed += 1
        entry["path"] = new_path
    return changed, problems

def target_exists(path):
    if mode == "native":
        return Path(path).is_file()
    prefix = "/app/data/uploads/"
    if not path.startswith(prefix):
        return False
    return (uploads_dir / path[len(prefix):]).is_file()

live = uploads_dir / "uploads.json"
if not live.is_file():
    raise SystemExit(f"missing {live}")
payload = json.loads(live.read_text())
changed, problems = rewrite(payload)
if problems:
    raise SystemExit("refusing to rewrite upload index:\n  " + "\n  ".join(problems))
missing = [v["path"] for v in payload.values() if isinstance(v, dict) and v.get("path") and not target_exists(v["path"])]
if missing:
    raise SystemExit("refusing to rewrite upload index; files missing:\n  " + "\n  ".join(missing))

if changed:
    backup = live.with_name(f"uploads.json.before-mode-{mode}-{stamp}")
    shutil.copy2(live, backup)
    live.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(f"    uploads: {len(payload)} entries, {changed} paths -> {new_root}")
    print(f"    uploads backup: {backup}")
else:
    print(f"    uploads: already {mode} -> {new_root}")

bak = uploads_dir / "uploads.json.bak"
if bak.is_file():
    bak_payload = json.loads(bak.read_text())
    bak_changed, bak_problems = rewrite(bak_payload)
    if bak_problems:
        print("    [warn] uploads.json.bak has unrecognised paths; left unchanged:", file=sys.stderr)
        for problem in bak_problems:
            print(f"      {problem}", file=sys.stderr)
    elif bak_changed:
        backup = bak.with_name(f"uploads.json.bak.before-mode-{mode}-{stamp}")
        shutil.copy2(bak, backup)
        bak.write_text(json.dumps(bak_payload, indent=2, ensure_ascii=False) + "\n")
        print(f"    uploads.bak: {bak_changed} paths -> {new_root}")
        print(f"    uploads.bak backup: {backup}")
PY
}

wait_for_health() {
  local bind port url i
  bind="$(grep -E '^APP_BIND=' "$ENV_FILE" | tail -n1 | cut -d= -f2- | tr -d '"' | xargs || true)"
  port="$(grep -E '^APP_PORT=' "$ENV_FILE" | tail -n1 | cut -d= -f2- | tr -d '"' | xargs || true)"
  [ -n "$bind" ] || bind="127.0.0.1"
  [ -n "$port" ] || port="7000"
  url="http://${bind}:${port}/api/health"
  for i in $(seq 1 180); do
    if curl -fsS --max-time 3 "$url" >/dev/null 2>&1; then
      info "health: $url"
      return 0
    fi
    sleep 1
  done
  compose ps || true
  compose logs --tail=120 odysseus || true
  die "health check failed: $url"
}

switch_native() {
  resolve_python
  log "Switching to native mode"
  if docker_app_running; then
    info "stopping odysseus container (ChromaDB/SearXNG/ntfy stay up)"
    compose stop odysseus
  else
    info "odysseus container is already stopped"
  fi

  wait_port_free || die "port 7000 is still in use: $(port_line). Stop the native app or other process first."

  set_env_values native
  rewrite_uploads native

  log "Starting dependencies"
  compose up -d chromadb searxng ntfy
  info "port 7000 is free; native mode is ready"

  if [ "$RUN" = "yes" ]; then
    info "starting: $PYTHON_BIN app.py"
    cd "$REPO_ROOT"
    exec "$PYTHON_BIN" app.py
  else
    info "next: cd $REPO_ROOT && $PYTHON_BIN app.py"
  fi
}

switch_docker() {
  log "Switching to Docker mode"
  if docker_app_running; then
    info "stopping odysseus container so paths/env can be updated safely"
    compose stop odysseus
  fi

  wait_port_free || die "port 7000 is in use by a native/other process: $(port_line). Stop it first."

  set_env_values docker
  rewrite_uploads docker

  log "Building and starting the Docker stack"
  info "rebuilding odysseus from the current checkout (source is baked into the image)"
  compose up -d --build odysseus
  wait_for_health
  info "Docker mode is ready at http://127.0.0.1:7000"
}

show_status() {
  log "Odysseus mode"
  if docker_app_running; then
    info "container: running"
  else
    info "container: stopped"
  fi
  if port_in_use; then
    info "port 7000: $(port_line)"
  else
    info "port 7000: free"
  fi
  info "env: $(grep -E '^(LLM_HOST|SEARXNG_INSTANCE)=' "$ENV_FILE" 2>/dev/null | tr '\n' ' ' || true)"
  python3 - "$UPLOADS_DIR" <<'PY'
import json
import sys
from pathlib import Path

p = Path(sys.argv[1]) / "uploads.json"
if not p.is_file():
    print("    uploads: index missing")
    raise SystemExit(0)
data = json.loads(p.read_text())
paths = [v.get("path", "") for v in data.values() if isinstance(v, dict) and v.get("path")]
if not paths:
    print("    uploads: empty")
elif all(x.startswith("/app/data/uploads/") for x in paths):
    print(f"    uploads: {len(paths)} entries -> container paths")
elif all(x.startswith("/") and "/data/uploads/" in x and not x.startswith("/app/data/uploads/") for x in paths):
    print(f"    uploads: {len(paths)} entries -> host paths")
else:
    print(f"    uploads: {len(paths)} entries -> mixed paths")
PY
  compose ps --format '{{.Service}} {{.State}}' 2>/dev/null || true
}

MODE="${1:-}"
[ -n "$MODE" ] || { usage; exit 2; }
shift || true
while [ $# -gt 0 ]; do
  case "$1" in
    --run) RUN="yes" ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
  shift
done

case "$MODE" in
  native) switch_native ;;
  docker)
    if [ "$RUN" = "yes" ]; then
      die "--run is only valid with native"
    fi
    switch_docker
    ;;
  status) show_status ;;
  -h|--help|help) usage ;;
  *) usage; exit 2 ;;
esac
