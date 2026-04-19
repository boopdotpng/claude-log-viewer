#!/usr/bin/env bash
set -euo pipefail

repo_dir="$(cd "$(dirname "$0")/.." && pwd)"
lock_file="/tmp/claude-log-viewer-parse.lock"
python_path="$repo_dir/python${PYTHONPATH:+:$PYTHONPATH}"

claude_dir="${CLAUDE_LOG_VIEWER_CLAUDE_DIR:-$HOME/.claude/projects}"
parsed_output="${CLAUDE_LOG_VIEWER_PARSED_DIR:-$repo_dir/generated/parsed}"
computer="${CLAUDE_LOG_VIEWER_COMPUTER:-$(hostname -s 2>/dev/null || echo local)}"
imports_dir="${CLAUDE_LOG_VIEWER_IMPORTS_DIR:-$repo_dir/imports}"
codex_search_root="${CLAUDE_LOG_VIEWER_CODEX_SEARCH_ROOT:-$HOME}"
codex_max_depth="${CLAUDE_LOG_VIEWER_CODEX_MAX_DEPTH:-3}"
opencode_db="${CLAUDE_LOG_VIEWER_OPENCODE_DB:-$HOME/.local/share/opencode/opencode.db}"
enable_claude="${CLAUDE_LOG_VIEWER_ENABLE_CLAUDE:-1}"
enable_codex="${CLAUDE_LOG_VIEWER_ENABLE_CODEX:-1}"
enable_opencode="${CLAUDE_LOG_VIEWER_ENABLE_OPENCODE:-1}"
session_id="${1:-}"

exec 9>"$lock_file"
flock 9

cd "$repo_dir"

cmd=(
  uv run python -m claude_log_viewer.parse_sessions
  --claude-dir "$claude_dir"
  --output "$parsed_output"
  --computer "$computer"
  --imports-dir "$imports_dir"
  --codex-search-root "$codex_search_root"
  --codex-max-depth "$codex_max_depth"
  --opencode-db "$opencode_db"
)

if [[ "$enable_claude" != "1" ]]; then
  cmd+=(--no-claude)
fi

if [[ "$enable_codex" != "1" ]]; then
  cmd+=(--no-codex)
fi

if [[ "$enable_opencode" != "1" ]]; then
  cmd+=(--no-opencode)
fi

if [[ -n "$session_id" ]]; then
  cmd+=(--session-id "$session_id")
fi

env PYTHONPATH="$python_path" UV_CACHE_DIR=/tmp/uv-cache "${cmd[@]}"
