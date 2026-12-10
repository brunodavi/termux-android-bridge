#!/data/data/com.termux/files/usr/bin/bash
# Regenerate the DEX, then build the wheel that contains it.
set -eu

ROOT="$(cd "$(dirname "$0")" && pwd)"

bash "$ROOT/build.sh"
python -m build --wheel --outdir "$ROOT/dist" "$ROOT"
