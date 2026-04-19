#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")/.." && pwd)"

claude_dir="${CLAUDE_LOG_VIEWER_CLAUDE_DIR:-$HOME/.claude/projects}"
imports_dir="${CLAUDE_LOG_VIEWER_IMPORTS_DIR:-$repo_dir/imports}"
opencode_db="${CLAUDE_LOG_VIEWER_OPENCODE_DB:-$HOME/.local/share/opencode/opencode.db}"
codex_search_root="${CLAUDE_LOG_VIEWER_CODEX_SEARCH_ROOT:-$HOME}"
codex_max_depth="${CLAUDE_LOG_VIEWER_CODEX_MAX_DEPTH:-3}"
enable_claude="${CLAUDE_LOG_VIEWER_ENABLE_CLAUDE:-1}"
enable_codex="${CLAUDE_LOG_VIEWER_ENABLE_CODEX:-1}"
enable_opencode="${CLAUDE_LOG_VIEWER_ENABLE_OPENCODE:-1}"
watch_timeout="${CLAUDE_LOG_VIEWER_WATCH_TIMEOUT:-30}"
debounce_seconds="${CLAUDE_LOG_VIEWER_WATCH_DEBOUNCE:-2}"

collect_watch_paths() {
  local path
  printf '%s\n' "$repo_dir/python"

  if [[ "$enable_claude" == "1" && -d "$claude_dir" ]]; then
    printf '%s\n' "$claude_dir"
  fi

  if [[ "$enable_claude" == "1" && -d "$imports_dir" ]]; then
    printf '%s\n' "$imports_dir"
  fi

  if [[ "$enable_opencode" == "1" && -d "$(dirname "$opencode_db")" ]]; then
    printf '%s\n' "$(dirname "$opencode_db")"
  fi

  if [[ "$enable_codex" == "1" ]]; then
    while IFS= read -r path; do
      [[ -n "$path" ]] && printf '%s\n' "$path"
    done < <(find "$codex_search_root" -maxdepth "$codex_max_depth" -type d -path '*/.codex/sessions' 2>/dev/null | sort -u)
  fi
}

wait_for_quiet() {
  local -a paths=("$@")
  while inotifywait \
    --quiet \
    --recursive \
    --timeout "$debounce_seconds" \
    --event close_write,create,delete,move,attrib \
    "${paths[@]}" >/dev/null 2>&1; do
    :
  done
}

refresh_now() {
  local session_id="${1:-}"
  echo "[$(date --iso-8601=seconds)] Refreshing parsed sessions"
  "$repo_dir/bin/refresh-runtime.sh" "$session_id"
}

extract_session_id() {
  local event_path="$1"
  local filename

  filename="$(basename "$event_path")"
  if [[ "$filename" == *.jsonl ]]; then
    printf '%s\n' "${filename%.jsonl}"
    return
  fi

  if [[ "$event_path" == */subagents/* ]]; then
    local parent_dir
    parent_dir="$(basename "$(dirname "$(dirname "$event_path")")")"
    if [[ -n "$parent_dir" && "$parent_dir" != "subagents" ]]; then
      printf '%s\n' "$parent_dir"
      return
    fi
  fi
}

cd "$repo_dir"
refresh_now

while true; do
  mapfile -t watch_paths < <(collect_watch_paths | sort -u)

  if [[ "${#watch_paths[@]}" -eq 0 ]]; then
    echo "[$(date --iso-8601=seconds)] No watch paths found; sleeping."
    sleep 10
    continue
  fi

  echo "[$(date --iso-8601=seconds)] Watching ${#watch_paths[@]} paths for live session updates"

  if event_path="$(inotifywait \
    --quiet \
    --recursive \
    --format '%w%f' \
    --timeout "$watch_timeout" \
    --event close_write,create,delete,move,attrib \
    "${watch_paths[@]}" 2>/dev/null)"; then
    wait_for_quiet "${watch_paths[@]}"
    session_id="$(extract_session_id "$event_path" || true)"
    refresh_now "$session_id"
  fi
done
