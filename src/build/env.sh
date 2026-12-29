#!/bin/bash
# The project's own Python environment (29 Dec 2026): makes .venv if it is not there yet and installs requirements.txt into it.
# Then run the tools with .venv/bin/python (they start their helpers with the same one). To add a package: put it in
# requirements.txt and run this again. Never `pip install` as root into the system's Python.
set -e
cd "$(dirname "$0")/.."
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install -q -r requirements.txt
.venv/bin/python -m pip check
echo "ready: $PWD/.venv ($(.venv/bin/python --version))"
