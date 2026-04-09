#!/usr/bin/env bash
# Export Claude Code conversations into a tar archive for import on another machine.
#
# Usage:
#   ./export_conversations.sh <computer-name>
#
# Produces: <computer-name>.tar.gz containing the ~/.claude/projects/ tree.
# Copy this file to the target machine's imports/ directory and re-run parse_sessions.py.

set -euo pipefail

if [[ $# -lt 1 ]]; then
    echo "Usage: $0 <computer-name>" >&2
    echo "  e.g. $0 mac" >&2
    exit 1
fi

NAME="$1"
CLAUDE_DIR="${CLAUDE_DIR:-$HOME/.claude}"
PROJECTS_DIR="$CLAUDE_DIR/projects"

if [[ ! -d "$PROJECTS_DIR" ]]; then
    echo "ERROR: No projects directory found at $PROJECTS_DIR" >&2
    exit 1
fi

OUTPUT="${NAME}.tar.gz"

echo "Archiving $PROJECTS_DIR -> $OUTPUT"

# Count sessions
N_SESSIONS=$(find "$PROJECTS_DIR" -maxdepth 2 -name '*.jsonl' | wc -l)
echo "Found $N_SESSIONS session files"

# Create tar from the claude dir so paths are relative: projects/-home-boop-foo/uuid.jsonl
tar czf "$OUTPUT" -C "$CLAUDE_DIR" projects/

SIZE=$(du -h "$OUTPUT" | cut -f1)
echo "Created $OUTPUT ($SIZE)"
echo ""
echo "Next steps:"
echo "  1. Copy $OUTPUT to the target machine"
echo "  2. Place it in claude-log-viewer/imports/"
echo "  3. Run: python3 scripts/parse_sessions.py --computer tens --imports-dir imports/"
