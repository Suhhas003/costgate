#!/usr/bin/env bash
# Build the website on Vercel: sample data and the engine bundle first, then the static pages.
set -euo pipefail
cd "$(dirname "$0")/.."

for name in python3.14 python3.13 python3.12 python3 python; do
  if "$name" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then
    python=$name
    break
  fi
done
: "${python:?CostGate needs Python 3.12 or newer}"

packages=$(mktemp -d)
"$python" -m pip install --quiet --disable-pip-version-check --target "$packages" .
PYTHONPATH="$packages" "$python" jobs/build_site_data.py
npm run build --prefix web
