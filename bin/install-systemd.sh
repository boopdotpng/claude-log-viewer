#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")/.." && pwd)"
unit_src_dir="$repo_dir/systemd/user"
unit_dst_dir="$HOME/.config/systemd/user"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
app_config_dir="$config_home/claude-log-viewer"
env_file="${CLAUDE_LOG_VIEWER_ENV_FILE:-$app_config_dir/claude-log-viewer.env}"
bind_addr="${CLAUDE_LOG_VIEWER_BIND:-0.0.0.0}"
port="${CLAUDE_LOG_VIEWER_PORT:-4311}"

mkdir -p "$unit_dst_dir" "$app_config_dir"

escape_systemd_value() {
  local value="$1"
  value="${value//\\/\\\\}"
  value="${value//|/\\|}"
  value="${value//&/\\&}"
  printf '%s' "$value"
}

render_unit() {
  local src="$1"
  local dst="$2"
  local repo_escaped env_escaped

  repo_escaped="$(escape_systemd_value "$repo_dir")"
  env_escaped="$(escape_systemd_value "$env_file")"

  sed \
    -e "s|@REPO_DIR@|$repo_escaped|g" \
    -e "s|@ENV_FILE@|$env_escaped|g" \
    "$src" > "$dst"
  chmod 0644 "$dst"
}

if [[ ! -f "$env_file" ]]; then
  cat > "$env_file" <<EOF
CLAUDE_LOG_VIEWER_BIND=$bind_addr
CLAUDE_LOG_VIEWER_PORT=$port
# CLAUDE_LOG_VIEWER_PARSED_DIR=$repo_dir/generated/parsed
# CLAUDE_LOG_VIEWER_RUNTIME_DB=$repo_dir/generated/parsed/sessions.sqlite
# CLAUDE_LOG_VIEWER_CLAUDE_DIR=$HOME/.claude/projects
# CLAUDE_LOG_VIEWER_CODEX_SEARCH_ROOT=$HOME
# CLAUDE_LOG_VIEWER_CODEX_MAX_DEPTH=3
# CLAUDE_LOG_VIEWER_OPENCODE_DB=$HOME/.local/share/opencode/opencode.db
# CLAUDE_LOG_VIEWER_IMPORTS_DIR=$repo_dir/imports
# CLAUDE_LOG_VIEWER_COMPUTER=my-machine
# CLAUDE_LOG_VIEWER_ENABLE_CLAUDE=1
# CLAUDE_LOG_VIEWER_ENABLE_CODEX=1
# CLAUDE_LOG_VIEWER_ENABLE_OPENCODE=1
# CLAUDE_LOG_VIEWER_ENABLE_FOLLOWUP=0
# CLAUDE_LOG_VIEWER_WATCH_TIMEOUT=30
# CLAUDE_LOG_VIEWER_WATCH_DEBOUNCE=2
EOF
fi

render_unit \
  "$unit_src_dir/claude-log-viewer-web.service" \
  "$unit_dst_dir/claude-log-viewer-web.service"
render_unit \
  "$unit_src_dir/claude-log-viewer-watch.service" \
  "$unit_dst_dir/claude-log-viewer-watch.service"
rm -f "$unit_dst_dir/claude-log-viewer-refresh.service" "$unit_dst_dir/claude-log-viewer-refresh.timer"

systemctl --user daemon-reload
systemctl --user disable --now claude-log-viewer-refresh.timer >/dev/null 2>&1 || true
systemctl --user stop claude-log-viewer-refresh.service >/dev/null 2>&1 || true
systemctl --user enable claude-log-viewer-web.service
systemctl --user enable claude-log-viewer-watch.service
systemctl --user restart claude-log-viewer-watch.service || systemctl --user start claude-log-viewer-watch.service
systemctl --user restart claude-log-viewer-web.service || systemctl --user start claude-log-viewer-web.service

if [[ ! -f "$repo_dir/dist/server/entry.mjs" ]]; then
  echo "warning: dist/server/entry.mjs is missing; run 'bun run build-ui' if the web service fails to start." >&2
fi

cat <<EOF
Installed user services from $repo_dir
Environment file: $env_file
Bind address default: $bind_addr
Port default: $port
EOF
