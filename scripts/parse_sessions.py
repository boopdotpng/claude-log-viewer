#!/usr/bin/env python3
"""Parse Claude Code JSONL session logs into structured JSON for the viewer."""
# Placeholder — implemented in feat/parser branch
import argparse

def main():
    parser = argparse.ArgumentParser(description="Parse Claude Code session logs")
    parser.add_argument("--claude-dir", default="~/.claude/projects", help="Claude projects directory")
    parser.add_argument("--output", default="./public/data/", help="Output directory")
    parser.add_argument("--session-id", help="Parse single session (for testing)")
    args = parser.parse_args()
    print(f"Parser placeholder: would read from {args.claude_dir} and write to {args.output}")

if __name__ == "__main__":
    main()
