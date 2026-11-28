#!/bin/bash
# Double-click in Finder to start MacTube Pro.
# First run (or after deps change) it creates/updates .venv. This folder is shared by two
# macOS accounts, so files are created group-writable (umask 002).

cd -- "$(dirname -- "$0")" || exit 1
umask 002

# Finder may launch with a minimal PATH.
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

if [[ ! -x .venv/bin/python ]]; then
    if ! command -v python3.13 >/dev/null 2>&1; then
        printf '%s\n' 'Python 3.13 is required: brew install python@3.13' >&2
        read -n 1 -s -r -p 'Press any key to close...'; exit 1
    fi
    echo 'Creating the Python environment (one time)…'
    python3.13 -m venv .venv || exit 1
fi

if ! .venv/bin/python -c 'import PySide6, qtawesome' >/dev/null 2>&1; then
    echo 'Installing MacTube’s Python packages (one time, ~150 MB)…'
    .venv/bin/python -m pip install --quiet -r requirements.txt || {
        read -n 1 -s -r -p 'Install failed. Press any key to close...'; exit 1; }
fi

exec .venv/bin/python mactube.py "$@"
