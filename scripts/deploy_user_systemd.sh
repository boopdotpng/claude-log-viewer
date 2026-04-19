#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")/.." && pwd)"

cd "$repo_dir"

bun run build
"$repo_dir/scripts/refresh_parsed.sh"

systemctl --user daemon-reload
systemctl --user restart claude-log-viewer-watch.service
systemctl --user restart claude-log-viewer-web.service

cat <<EOF
Updated claude-log-viewer user deployment from $repo_dir
- rebuilt Astro server bundle
- refreshed SQLite runtime database
- restarted watch and web services
EOF
