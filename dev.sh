#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")" && pwd)"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
env_file="${CLAUDE_LOG_VIEWER_ENV_FILE:-$config_home/claude-log-viewer/claude-log-viewer.env}"
astro_bin="$repo_dir/node_modules/.bin/astro"

if [[ -f "$env_file" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$env_file"
  set +a
fi

if [[ ! -x "$astro_bin" ]]; then
  echo "Missing $astro_bin. Run 'bun install' first."
  exit 1
fi

cleanup() {
  if [[ -n "${watcher_pid:-}" ]]; then
    kill "$watcher_pid" >/dev/null 2>&1 || true
    wait "$watcher_pid" 2>/dev/null || true
  fi
}

trap cleanup EXIT INT TERM

if command -v inotifywait >/dev/null 2>&1; then
  "$repo_dir/bin/watch-runtime.sh" &
  watcher_pid="$!"
else
  echo "inotifywait is not installed; doing a one-time refresh and starting Astro dev without live parser refreshes."
  "$repo_dir/bin/refresh-runtime.sh"
fi

cd "$repo_dir"
"$astro_bin" dev --host "${CLAUDE_LOG_VIEWER_BIND:-0.0.0.0}"
