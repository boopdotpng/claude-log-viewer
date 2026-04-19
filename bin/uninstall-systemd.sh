#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")/.." && pwd)"
unit_dst_dir="$HOME/.config/systemd/user"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
app_config_dir="$config_home/claude-log-viewer"
env_file="${CLAUDE_LOG_VIEWER_ENV_FILE:-$app_config_dir/claude-log-viewer.env}"

keep_deps="0"
for arg in "$@"; do
  case "$arg" in
    --keep-node-modules) keep_deps="1" ;;
    -h|--help)
      cat <<USAGE
Usage: ./uninstall.sh [--keep-node-modules]

Removes everything the installer created:
  - user systemd units (web + watch)
  - env file at $env_file
  - $repo_dir/dist, $repo_dir/generated/parsed, $repo_dir/node_modules

Pass --keep-node-modules to leave node_modules in place.
USAGE
      exit 0
      ;;
  esac
done

systemctl --user disable --now claude-log-viewer-web.service claude-log-viewer-watch.service 2>/dev/null || true

removed=()
remove() {
  local target="$1"
  if [[ -e "$target" || -L "$target" ]]; then
    rm -rf -- "$target"
    removed+=("$target")
  fi
}

remove "$unit_dst_dir/claude-log-viewer-web.service"
remove "$unit_dst_dir/claude-log-viewer-watch.service"
remove "$env_file"
remove "$repo_dir/dist"
remove "$repo_dir/generated/parsed"
[[ "$keep_deps" == "1" ]] || remove "$repo_dir/node_modules"

if [[ -d "$app_config_dir" ]] && [[ -z "$(find "$app_config_dir" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]]; then
  rmdir "$app_config_dir" && removed+=("$app_config_dir")
fi
if [[ -d "$repo_dir/generated" ]] && [[ -z "$(find "$repo_dir/generated" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]]; then
  rmdir "$repo_dir/generated" && removed+=("$repo_dir/generated")
fi

systemctl --user daemon-reload 2>/dev/null || true
systemctl --user reset-failed 2>/dev/null || true

if (( ${#removed[@]} == 0 )); then
  echo "Nothing to remove."
else
  echo "Removed:"
  for p in "${removed[@]}"; do echo "  $p"; done
fi
