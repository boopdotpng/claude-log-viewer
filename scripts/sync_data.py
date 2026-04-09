#!/usr/bin/env python3
"""Refresh parsed session data, generated titles, and search embeddings."""

import argparse
import shlex
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
EMBED_PROJECT_DIR = PROJECT_DIR.parent / "torch-embedding"
EMBED_PYTHON = EMBED_PROJECT_DIR / ".venv" / "bin" / "python"


def run_step(cmd: list[str], cwd: Path, *, required: bool = True) -> bool:
    print(f"\n==> {shlex.join(cmd)}")
    try:
        subprocess.run(cmd, cwd=cwd, check=True)
        return True
    except subprocess.CalledProcessError as exc:
        if required:
            raise
        print(
            f"WARNING: command failed with exit code {exc.returncode}: {shlex.join(cmd)}",
            file=sys.stderr,
        )
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh claude-log-viewer data.")
    parser.add_argument(
        "--claude-dir",
        default="~/.claude/projects",
        help="Claude projects directory (default: ~/.claude/projects).",
    )
    parser.add_argument(
        "--output",
        default=str(PROJECT_DIR / "public" / "data"),
        help="Output directory for parsed session data.",
    )
    parser.add_argument(
        "--computer",
        default=None,
        help="Computer name tag for local sessions.",
    )
    parser.add_argument(
        "--imports-dir",
        default=None,
        help="Directory containing imported .tar.gz archives.",
    )
    parser.add_argument(
        "--codex-search-root",
        default="~",
        help="Root directory to scan for local `.codex/sessions` trees (default: ~).",
    )
    parser.add_argument(
        "--codex-max-depth",
        type=int,
        default=3,
        help="Maximum directory depth to scan below --codex-search-root (default: 3).",
    )
    args = parser.parse_args()

    output_dir = Path(args.output).expanduser().resolve()
    sessions_dir = output_dir / "sessions"
    search_dir = output_dir / "search"

    parse_cmd = [
        sys.executable,
        str(PROJECT_DIR / "scripts" / "parse_sessions.py"),
        "--claude-dir",
        args.claude_dir,
        "--output",
        str(output_dir),
    ]
    if args.computer:
        parse_cmd.extend(["--computer", args.computer])
    if args.imports_dir:
        parse_cmd.extend(["--imports-dir", args.imports_dir])
    if args.codex_search_root:
        parse_cmd.extend(["--codex-search-root", args.codex_search_root])
    parse_cmd.extend(["--codex-max-depth", str(args.codex_max_depth)])

    run_step(parse_cmd, PROJECT_DIR)
    run_step(
        [
            sys.executable,
            str(PROJECT_DIR / "scripts" / "generate_titles_claude.py"),
        ],
        PROJECT_DIR,
        required=False,
    )
    embed_python = str(EMBED_PYTHON) if EMBED_PYTHON.exists() else sys.executable
    run_step(
        [
            embed_python,
            str(EMBED_PROJECT_DIR / "embed_sessions.py"),
            "--sessions-dir",
            str(sessions_dir),
            "--output",
            str(search_dir),
        ],
        EMBED_PROJECT_DIR,
        required=False,
    )


if __name__ == "__main__":
    main()
