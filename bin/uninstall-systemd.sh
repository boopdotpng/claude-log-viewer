#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")/.." && pwd)"
unit_dst_dir="$HOME/.config/systemd/user"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
app_config_dir="$config_home/claude-log-viewer"
env_file="${CLAUDE_LOG_VIEWER_ENV_FILE:-$app_config_dir/claude-log-viewer.env}"

systemctl --user disable --now claude-log-viewer-web.service claude-log-viewer-watch.service || true
systemctl --user disable --now claude-log-viewer-refresh.timer >/dev/null 2>&1 || true
systemctl --user stop claude-log-viewer-refresh.service >/dev/null 2>&1 || true

rm -f \
  "$unit_dst_dir/claude-log-viewer-web.service" \
  "$unit_dst_dir/claude-log-viewer-watch.service" \
  "$unit_dst_dir/claude-log-viewer-refresh.service" \
  "$unit_dst_dir/claude-log-viewer-refresh.timer"

rm -f "$env_file"

if [[ -d "$app_config_dir" ]] && [[ -z "$(find "$app_config_dir" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]]; then
  rmdir "$app_config_dir"
fi

systemctl --user daemon-reload
systemctl --user reset-failed || true

cat <<EOF
Removed claude-log-viewer user services installed from $repo_dir
Removed environment file: $env_file
EOF
