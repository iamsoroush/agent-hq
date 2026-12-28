#!/usr/bin/env bash
set -eu
root="$HOME/.local/share/agent-hq"
if [[ ! -x "$root/venv/bin/python" || ! -f "$root/src/start.py" ]]; then
    echo 'Run bash install.sh from the AgentHQ checkout first.' >&2
    exit 1
fi
exec "$root/venv/bin/python" "$root/src/start.py" "$@"
