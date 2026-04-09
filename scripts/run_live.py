#!/usr/bin/env python3
"""Serve the built app while live-serving public/data and refreshing it on file changes."""

import argparse
import json
import os
import posixpath
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

PROJECT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = PROJECT_DIR / "dist"
LIVE_DATA_DIR = PROJECT_DIR / "public" / "data"


def discover_codex_session_dirs(search_root: Path, max_depth: int) -> list[str]:
    """Find local `.codex/sessions` trees to watch without recursing through all of ~."""
    if not search_root.exists():
        return []

    results: set[str] = set()

    def walk(current_dir: Path, depth: int) -> None:
        codex_sessions = current_dir / ".codex" / "sessions"
        if codex_sessions.is_dir():
            results.add(str(codex_sessions))
        if depth >= max_depth:
            return
        try:
            children = sorted(current_dir.iterdir(), key=lambda p: p.name)
        except OSError:
            return
        for child in children:
            if not child.is_dir() or child.name.startswith("."):
                continue
            walk(child, depth + 1)

    walk(search_root.resolve(), 0)
    return sorted(results)


def build_sync_command(args: argparse.Namespace) -> list[str]:
    cmd = [
        sys.executable,
        str(PROJECT_DIR / "scripts" / "sync_data.py"),
        "--claude-dir",
        args.claude_dir,
        "--output",
        str(args.output_dir),
    ]
    if args.computer:
        cmd.extend(["--computer", args.computer])
    if args.imports_dir:
        cmd.extend(["--imports-dir", args.imports_dir])
    if args.codex_search_root:
        cmd.extend(["--codex-search-root", args.codex_search_root])
    cmd.extend(["--codex-max-depth", str(args.codex_max_depth)])
    return cmd


def is_relevant_event(path_str: str) -> bool:
    return (
        path_str.endswith(".jsonl")
        and "/subagents/" not in path_str
        and "/.extracted-" not in path_str
    ) or path_str.endswith(".tar.gz")


class LiveDataHandler(SimpleHTTPRequestHandler):
    dist_dir = DIST_DIR
    data_dir = LIVE_DATA_DIR
    local_computer = "tens"
    claude_dir = os.path.expanduser("~/.claude/projects")
    codex_dir = os.path.expanduser("~/.codex/sessions")
    imports_dir: str | None = None

    def translate_path(self, path: str) -> str:
        parsed = urlparse(path)
        rel_path = posixpath.normpath(unquote(parsed.path))
        parts = [p for p in rel_path.split("/") if p and p not in {".", ".."}]

        if parts[:1] == ["data"]:
            base_dir = self.data_dir
            parts = parts[1:]
        else:
            base_dir = self.dist_dir

        return str(Path(base_dir, *parts))

    def send_head(self):
        parsed_path = urlparse(self.path).path
        translated = Path(self.translate_path(self.path))

        if parsed_path in {"", "/"}:
            self.path = "/index.html"
        elif (
            not parsed_path.startswith("/data/")
            and not translated.exists()
            and "." not in Path(parsed_path).name
        ):
            self.path = "/index.html"

        return super().send_head()

    def end_headers(self) -> None:
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Embedder-Policy", "credentialless")
        if urlparse(self.path).path.startswith("/data/"):
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def send_json(self, status_code: int, payload: dict) -> None:
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def read_json_body(self) -> dict:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(content_length) if content_length > 0 else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError("Request body must be valid JSON") from exc
        if not isinstance(payload, dict):
            raise ValueError("Request body must be a JSON object")
        return payload

    def run_delete_session(
        self,
        session_id: str,
        computer: str | None,
        source: str | None,
    ) -> dict:
        cmd = [
            sys.executable,
            str(PROJECT_DIR / "scripts" / "delete_session.py"),
            "--session-id",
            session_id,
            "--local-computer",
            self.local_computer,
            "--claude-dir",
            self.claude_dir,
            "--codex-dir",
            self.codex_dir,
            "--data-dir",
            str(self.data_dir),
        ]
        if self.imports_dir:
            cmd.extend(["--imports-dir", self.imports_dir])
        if computer:
            cmd.extend(["--computer", computer])
        if source:
            cmd.extend(["--source", source])

        completed = subprocess.run(
            cmd,
            cwd=PROJECT_DIR,
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            message = (
                completed.stderr.strip()
                or completed.stdout.strip()
                or f"delete_session.py failed with code {completed.returncode}"
            )
            raise RuntimeError(message)

        try:
            return json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Unexpected delete_session.py output: {completed.stdout}"
            ) from exc

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/sessions/delete":
            self.send_json(404, {"ok": False, "error": "Not found"})
            return

        try:
            body = self.read_json_body()
            session_id = str(body.get("sessionId", "")).strip()
            computer = body.get("computer")
            if not isinstance(computer, str) or not computer.strip():
                computer = None
            source = body.get("source")
            if not isinstance(source, str) or not source.strip():
                source = None

            if not session_id:
                self.send_json(400, {"ok": False, "error": "sessionId is required"})
                return

            result = self.run_delete_session(session_id, computer, source)
            self.send_json(200, {"ok": True, **result})
        except ValueError as exc:
            self.send_json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:  # pragma: no cover - server-side safeguard
            self.send_json(500, {"ok": False, "error": str(exc)})


class RefreshLoop:
    def __init__(self, args: argparse.Namespace):
        self.args = args
        self.sync_cmd = build_sync_command(args)
        self.refresh_requested = threading.Event()
        self.stop_requested = threading.Event()
        self.refresh_lock = threading.Lock()
        self.watcher_thread: threading.Thread | None = None
        self.runner_thread: threading.Thread | None = None

    def refresh(self, reason: str) -> None:
        with self.refresh_lock:
            print(f"\n[refresh] {reason}")
            print(f"[refresh] running {shlex.join(self.sync_cmd)}")
            subprocess.run(self.sync_cmd, cwd=PROJECT_DIR, check=True)
            print("[refresh] complete")

    def request_refresh(self) -> None:
        self.refresh_requested.set()

    def watch(self) -> None:
        if shutil.which("inotifywait") is None:
            print("ERROR: inotifywait is required for --watch mode.", file=sys.stderr)
            self.stop_requested.set()
            return

        watch_dirs = [self.args.claude_dir]
        if self.args.imports_dir:
            watch_dirs.append(self.args.imports_dir)
        watch_dirs.extend(
            discover_codex_session_dirs(
                Path(self.args.codex_search_root),
                self.args.codex_max_depth,
            )
        )
        watch_dirs = sorted(dict.fromkeys(watch_dirs))

        cmd = [
            "inotifywait",
            "-m",
            "-r",
            "-e",
            "close_write,create,delete,move",
            "--format",
            "%w%f",
            *watch_dirs,
        ]
        print(f"[watch] running {shlex.join(cmd)}")
        proc = subprocess.Popen(
            cmd,
            cwd=PROJECT_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            assert proc.stdout is not None
            for raw_line in proc.stdout:
                if self.stop_requested.is_set():
                    break
                changed_path = raw_line.strip()
                if not changed_path:
                    continue
                if is_relevant_event(changed_path):
                    print(f"[watch] change detected: {changed_path}")
                    self.request_refresh()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    def run_requested_refreshes(self) -> None:
        while not self.stop_requested.is_set():
            if not self.refresh_requested.wait(timeout=0.5):
                continue

            while True:
                self.refresh_requested.clear()
                time.sleep(self.args.debounce_seconds)
                if not self.refresh_requested.is_set():
                    break

            try:
                self.refresh("file change detected")
            except subprocess.CalledProcessError as exc:
                print(f"[refresh] failed with exit code {exc.returncode}", file=sys.stderr)

    def start(self) -> None:
        self.runner_thread = threading.Thread(
            target=self.run_requested_refreshes,
            name="refresh-runner",
            daemon=True,
        )
        self.runner_thread.start()

        if self.args.watch:
            self.watcher_thread = threading.Thread(
                target=self.watch,
                name="watcher",
                daemon=True,
            )
            self.watcher_thread.start()

    def stop(self) -> None:
        self.stop_requested.set()
        self.refresh_requested.set()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run claude-log-viewer in live mode.")
    parser.add_argument(
        "--claude-dir",
        default="~/.claude/projects",
        help="Claude projects directory to watch.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=LIVE_DATA_DIR,
        help="Live data output directory.",
    )
    parser.add_argument(
        "--imports-dir",
        default=None,
        help="Directory containing imported archives to watch.",
    )
    parser.add_argument(
        "--computer",
        default=None,
        help="Computer name tag for local sessions.",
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
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Host interface to bind.",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=4173,
        help="Port to bind (default: 4173).",
    )
    parser.add_argument(
        "--debounce-seconds",
        type=float,
        default=2.0,
        help="How long to debounce file events before refreshing.",
    )
    parser.add_argument(
        "--skip-initial-refresh",
        action="store_true",
        help="Skip the initial data refresh on startup.",
    )
    parser.add_argument(
        "--no-watch",
        dest="watch",
        action="store_false",
        help="Serve live data without watching for changes.",
    )
    parser.set_defaults(watch=True)
    args = parser.parse_args()

    args.claude_dir = os.path.expanduser(args.claude_dir)
    if args.imports_dir:
        args.imports_dir = os.path.expanduser(args.imports_dir)
    args.codex_search_root = os.path.expanduser(args.codex_search_root)
    args.output_dir = args.output_dir.expanduser().resolve()

    if not DIST_DIR.exists():
        print(
            f"ERROR: built frontend not found at {DIST_DIR}. Run `bun run build:ui` first.",
            file=sys.stderr,
        )
        sys.exit(1)

    LiveDataHandler.dist_dir = DIST_DIR
    LiveDataHandler.data_dir = args.output_dir
    LiveDataHandler.local_computer = args.computer or "tens"
    LiveDataHandler.claude_dir = args.claude_dir
    LiveDataHandler.codex_dir = str(Path("~/.codex/sessions").expanduser().resolve())
    LiveDataHandler.imports_dir = args.imports_dir

    refresh_loop = RefreshLoop(args)

    if not args.skip_initial_refresh:
        refresh_loop.refresh("initial startup refresh")

    refresh_loop.start()

    server = ThreadingHTTPServer(
        (args.host, args.port),
        partial(LiveDataHandler),
    )

    def handle_shutdown(signum, _frame) -> None:
        print(f"\n[server] received signal {signum}, shutting down")
        refresh_loop.stop()
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    print(f"[server] serving dist from {DIST_DIR}")
    print(f"[server] serving live data from {args.output_dir}")
    print(f"[server] listening on http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
