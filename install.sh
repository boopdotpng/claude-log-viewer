#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

need() {
  if ! command -v "$1" >/dev/null 2>&1; then
    printf 'missing: %s — %s\n' "$1" "$2" >&2
    exit 1
  fi
}

need node "install Node.js (the production server runs the Astro node bundle)"
need uv   "install uv: https://docs.astral.sh/uv/"

if command -v bun >/dev/null 2>&1; then
  echo "Installing JS deps with bun…"
  bun install --silent
elif command -v npm >/dev/null 2>&1; then
  echo "Installing JS deps with npm…"
  npm install --silent --no-fund --no-audit
else
  echo "missing: bun or npm — install Bun: https://bun.sh/" >&2
  exit 1
fi

exec node ./bin/install.mjs "$@"
