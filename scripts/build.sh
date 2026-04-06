#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

echo "=== Step 1: Parse sessions ==="
python3 "$SCRIPT_DIR/parse_sessions.py" --output "$PROJECT_DIR/public/data/"

echo "=== Step 2: Generate embeddings ==="
cd /home/boop/web/torch-embedding
.venv/bin/python embed_sessions.py \
  --sessions-dir "$PROJECT_DIR/public/data/sessions/" \
  --output "$PROJECT_DIR/public/data/search/"

echo "=== Step 3: Build frontend ==="
cd "$PROJECT_DIR"
bun run build

echo "=== Done! Run 'bun run preview' to view ==="
