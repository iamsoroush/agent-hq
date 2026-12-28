#!/usr/bin/env bash
# Install into user-owned directories. Do not modify projects or CLI settings.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
if [[ "$(uname -s)" != Linux ]]; then
    echo 'AgentHQ requires Linux with /proc and inotify.' >&2
    exit 1
fi
python="${PYTHON:-python3}"
"$python" -c 'import sys; sys.exit("AgentHQ needs Python 3.11 or later.") if sys.version_info < (3, 11) else None'
dest="$HOME/.local/share/agent-hq"
mkdir -p "$dest/src" "$dest/tests" "$dest/run" "$HOME/.local/bin"
"$python" -m venv "$dest/venv"
"$dest/venv/bin/python" -m pip install --disable-pip-version-check -r requirements.txt
if [[ "$(pwd -P)" != "$(cd "$dest" && pwd -P)" ]]; then
    cp src/*.{py,html,js,css,json} "$dest/src/"
    cp tests/*.py "$dest/tests/"
    cp demo.html agent-hq.sh README.md OFL.txt requirements.txt "$dest/"
fi
install -m 700 "$dest/agent-hq.sh" "$HOME/.local/bin/agent-hq"
echo 'Installed. From a project directory, run:'
echo '  ~/.local/bin/agent-hq run --project "$PWD"'
