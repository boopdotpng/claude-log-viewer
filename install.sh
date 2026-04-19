#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")" && pwd)"
config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
app_config_dir="$config_home/claude-log-viewer"
env_file="${CLAUDE_LOG_VIEWER_ENV_FILE:-$app_config_dir/claude-log-viewer.env}"

mkdir -p "$app_config_dir"

if [[ -f "$env_file" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$env_file"
  set +a
fi

default_bind="${CLAUDE_LOG_VIEWER_BIND:-0.0.0.0}"
default_port="${CLAUDE_LOG_VIEWER_PORT:-4311}"
default_enable_claude="${CLAUDE_LOG_VIEWER_ENABLE_CLAUDE:-1}"
default_enable_codex="${CLAUDE_LOG_VIEWER_ENABLE_CODEX:-1}"
default_enable_opencode="${CLAUDE_LOG_VIEWER_ENABLE_OPENCODE:-1}"
default_install_systemd="1"
if [[ -f "$HOME/.config/systemd/user/claude-log-viewer-web.service" ]]; then
  default_install_systemd="1"
fi

prompt_choice() {
  local prompt="$1"
  local default="$2"
  local reply

  read -r -p "$prompt " reply
  if [[ -z "$reply" ]]; then
    reply="$default"
  fi
  printf '%s\n' "$reply"
}

prompt_yes_no() {
  local prompt="$1"
  local default="$2"
  local reply

  while true; do
    read -r -p "$prompt " reply
    if [[ -z "$reply" ]]; then
      reply="$default"
    fi
    case "${reply,,}" in
      y|yes|1|true) printf '1\n'; return ;;
      n|no|0|false) printf '0\n'; return ;;
    esac
    echo "Please answer y or n."
  done
}

print_header() {
  cat <<'EOF'

claude-log-viewer installer
===========================
This will:
  1. write your local runtime config
  2. install JS dependencies with bun or npm
  3. parse your selected providers into SQLite
  4. build the Astro app
  5. optionally install or update the user systemd services

EOF
}

require_command() {
  local name="$1"
  local help_text="$2"
  if ! command -v "$name" >/dev/null 2>&1; then
    echo "Missing required command: $name" >&2
    echo "$help_text" >&2
    exit 1
  fi
}

detect_js_runner() {
  if command -v bun >/dev/null 2>&1; then
    js_runner="bun"
    js_install_cmd=(bun install)
    js_build_cmd=(bun run build)
    return
  fi

  if command -v npm >/dev/null 2>&1; then
    js_runner="npm"
    js_install_cmd=(npm install)
    js_build_cmd=(npm run build)
    return
  fi

  echo "Missing required JavaScript package manager: bun or npm" >&2
  echo "Install Bun first: https://bun.sh/ or use a Node.js install that includes npm." >&2
  exit 1
}

write_env_file() {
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
CLAUDE_LOG_VIEWER_ENABLE_CLAUDE=$enable_claude
CLAUDE_LOG_VIEWER_ENABLE_CODEX=$enable_codex
CLAUDE_LOG_VIEWER_ENABLE_OPENCODE=$enable_opencode
# CLAUDE_LOG_VIEWER_ENABLE_FOLLOWUP=0
# CLAUDE_LOG_VIEWER_WATCH_TIMEOUT=30
# CLAUDE_LOG_VIEWER_WATCH_DEBOUNCE=2
EOF
}

warn_for_missing_selected_sources() {
  local warned="0"
  local claude_dir="${CLAUDE_LOG_VIEWER_CLAUDE_DIR:-$HOME/.claude/projects}"
  local opencode_db="${CLAUDE_LOG_VIEWER_OPENCODE_DB:-$HOME/.local/share/opencode/opencode.db}"

  if [[ "$enable_claude" == "1" && ! -d "$claude_dir" ]]; then
    echo "Warning: Claude is enabled but $claude_dir does not exist yet."
    warned="1"
  fi

  if [[ "$enable_opencode" == "1" && ! -f "$opencode_db" ]]; then
    echo "Warning: OpenCode is enabled but $opencode_db does not exist yet."
    warned="1"
  fi

  if [[ "$warned" == "1" ]]; then
    echo "The install can still continue. Missing providers will simply contribute no sessions until their data appears."
    echo
  fi
}

print_header

echo "Bind mode:"
echo "  1) Localhost only (127.0.0.1)"
echo "  2) All interfaces, including localhost and Tailscale/LAN (0.0.0.0)"
bind_choice="$(prompt_choice "Choose bind mode [1/2]:" "$([[ "$default_bind" == "127.0.0.1" ]] && echo 1 || echo 2)")"
case "$bind_choice" in
  1) bind_addr="127.0.0.1" ;;
  2) bind_addr="0.0.0.0" ;;
  *) echo "Invalid bind mode: $bind_choice" >&2; exit 1 ;;
esac

echo
echo "Providers:"
enable_claude="$(prompt_yes_no "  Enable Claude sessions? [Y/n]:" "$([[ "$default_enable_claude" == "1" ]] && echo y || echo n)")"
enable_codex="$(prompt_yes_no "  Enable Codex sessions? [Y/n]:" "$([[ "$default_enable_codex" == "1" ]] && echo y || echo n)")"
enable_opencode="$(prompt_yes_no "  Enable OpenCode sessions? [Y/n]:" "$([[ "$default_enable_opencode" == "1" ]] && echo y || echo n)")"

if [[ "$enable_claude" != "1" && "$enable_codex" != "1" && "$enable_opencode" != "1" ]]; then
  echo "At least one provider must be enabled." >&2
  exit 1
fi

echo
port="$(prompt_choice "Prod port [$default_port]:" "$default_port")"
if [[ ! "$port" =~ ^[0-9]+$ ]] || (( port < 1 || port > 65535 )); then
  echo "Port must be a number between 1 and 65535." >&2
  exit 1
fi

echo
install_systemd="$(prompt_yes_no "Install or update user systemd services? [Y/n]:" "$([[ "$default_install_systemd" == "1" ]] && echo y || echo n)")"

echo
echo "Summary:"
echo "  Bind: $bind_addr"
echo "  Port: $port"
echo "  Claude: $([[ "$enable_claude" == "1" ]] && echo enabled || echo disabled)"
echo "  Codex: $([[ "$enable_codex" == "1" ]] && echo enabled || echo disabled)"
echo "  OpenCode: $([[ "$enable_opencode" == "1" ]] && echo enabled || echo disabled)"
echo "  User services: $([[ "$install_systemd" == "1" ]] && echo install/update || echo skip)"
echo

confirm="$(prompt_yes_no "Continue? [Y/n]:" "y")"
if [[ "$confirm" != "1" ]]; then
  echo "Install cancelled."
  exit 0
fi

require_command node "Install Node.js first. The production server runs the Astro node bundle with 'node'."
require_command uv "Install uv first: https://docs.astral.sh/uv/"
detect_js_runner

if [[ "$install_systemd" == "1" ]]; then
  require_command systemctl "systemctl is required for the user service install path."
  require_command inotifywait "Install inotify-tools first so the live watcher can watch provider/session changes."
fi

write_env_file
warn_for_missing_selected_sources

echo "Installing JavaScript dependencies with $js_runner..."
(cd "$repo_dir" && "${js_install_cmd[@]}")

echo "Refreshing the SQLite runtime database..."
(cd "$repo_dir" && ./bin/refresh-runtime.sh)

echo "Building the Astro app..."
(cd "$repo_dir" && "${js_build_cmd[@]}")

if [[ "$install_systemd" == "1" ]]; then
  echo "Installing or updating user systemd services..."
  (cd "$repo_dir" && ./bin/install-systemd.sh)
fi

echo
echo "Done."
echo "Config file: $env_file"

if [[ "$install_systemd" == "1" ]]; then
  echo "Service status:"
  echo "  systemctl --user status claude-log-viewer-web.service"
  echo "  systemctl --user status claude-log-viewer-watch.service"
  echo "Uninstall:"
  echo "  ./uninstall.sh"
else
  echo "Services were not installed."
  echo "When you want the always-on prod deployment, rerun ./install.sh and choose the systemd option."
fi
