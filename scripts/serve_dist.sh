#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")/.." && pwd)"
bind_addr="${CLAUDE_LOG_VIEWER_BIND:-127.0.0.1}"
port="${CLAUDE_LOG_VIEWER_PORT:-4311}"
server_entry="$repo_dir/dist/server/entry.mjs"

if [[ ! -f "$server_entry" ]]; then
  echo "dist/server/entry.mjs does not exist yet. Run 'bun run build-ui' first."
  exit 1
fi

cd "$repo_dir"
export HOST="$bind_addr"
export PORT="$port"
exec node "$server_entry"
