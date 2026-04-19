#!/usr/bin/env python3
"""SQLite persistence helpers for parsed Claude Log Viewer sessions."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = "1"
DB_BASENAME = "sessions.sqlite"
DB_FILE_SUFFIXES = {".db", ".sqlite", ".sqlite3"}


def resolve_database_path(output: Path) -> Path:
    """Resolve a CLI output path into the canonical SQLite database file path."""
    if output.exists() and output.is_dir():
        return output / DB_BASENAME
    if output.suffix.lower() in DB_FILE_SUFFIXES:
        return output
    if output.suffix:
        return output
    return output / DB_BASENAME


def connect_database(db_path: Path) -> sqlite3.Connection:
    """Open the viewer database with pragmatic defaults for local ingestion."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA temp_store = MEMORY")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def initialize_schema(conn: sqlite3.Connection) -> None:
    """Create the canonical session schema if it does not already exist."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS app_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            source_kind TEXT NOT NULL,
            source_path TEXT NOT NULL,
            source_fingerprint TEXT NOT NULL,
            parser_cache_key TEXT NOT NULL,
            slug TEXT,
            source_title TEXT,
            title TEXT NOT NULL,
            title_kind TEXT NOT NULL,
            summary TEXT NOT NULL,
            summary_kind TEXT NOT NULL,
            project TEXT NOT NULL DEFAULT '',
            cwd TEXT NOT NULL DEFAULT '',
            git_branch TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL DEFAULT '',
            start_ts TEXT,
            end_ts TEXT,
            turn_count INTEGER NOT NULL DEFAULT 0,
            resume_cmd TEXT NOT NULL DEFAULT '',
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            cache_read_input_tokens INTEGER NOT NULL DEFAULT 0,
            cache_creation_input_tokens INTEGER NOT NULL DEFAULT 0,
            computer TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            last_ingested_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_sessions_end_ts ON sessions(end_ts DESC, start_ts DESC);
        CREATE INDEX IF NOT EXISTS idx_sessions_source ON sessions(source, end_ts DESC, start_ts DESC);
        CREATE INDEX IF NOT EXISTS idx_sessions_project ON sessions(project, end_ts DESC, start_ts DESC);

        CREATE TABLE IF NOT EXISTS session_turns (
            session_id TEXT NOT NULL,
            turn_index INTEGER NOT NULL,
            timestamp TEXT,
            user_text TEXT,
            PRIMARY KEY (session_id, turn_index),
            FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_session_turns_timestamp
        ON session_turns(session_id, turn_index, timestamp);

        CREATE TABLE IF NOT EXISTS session_blocks (
            session_id TEXT NOT NULL,
            turn_index INTEGER NOT NULL,
            block_index INTEGER NOT NULL,
            type TEXT NOT NULL,
            content TEXT,
            name TEXT,
            summary TEXT,
            description TEXT,
            agent_type TEXT,
            final_output TEXT,
            PRIMARY KEY (session_id, turn_index, block_index),
            FOREIGN KEY (session_id, turn_index)
                REFERENCES session_turns(session_id, turn_index)
                ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_session_blocks_turn
        ON session_blocks(session_id, turn_index, block_index);

        CREATE VIEW IF NOT EXISTS session_list_items AS
        SELECT
            id,
            source,
            source_kind,
            title,
            title_kind,
            summary,
            summary_kind,
            source_title,
            project,
            cwd,
            git_branch,
            model,
            start_ts,
            end_ts,
            turn_count,
            resume_cmd,
            input_tokens,
            output_tokens,
            cache_read_input_tokens,
            cache_creation_input_tokens,
            computer,
            slug
        FROM sessions;
        """
    )
    set_app_meta(conn, "schema_version", SCHEMA_VERSION)


def set_app_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    """Persist a small piece of app-level metadata."""
    conn.execute(
        """
        INSERT INTO app_meta(key, value)
        VALUES(?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (key, value),
    )


def load_session_cache_keys(conn: sqlite3.Connection) -> dict[str, str]:
    """Return the stored parser cache key for every known session."""
    rows = conn.execute("SELECT id, parser_cache_key FROM sessions").fetchall()
    return {str(row["id"]): str(row["parser_cache_key"]) for row in rows}


def touch_cached_session(
    conn: sqlite3.Connection,
    session_id: str,
    *,
    source_path: str,
    source_kind: str,
    source_fingerprint: str,
    parser_cache_key: str,
    ingested_at: str,
) -> None:
    """Refresh discovery metadata for an unchanged session without rewriting turns."""
    conn.execute(
        """
        UPDATE sessions
        SET
            source_path = ?,
            source_kind = ?,
            source_fingerprint = ?,
            parser_cache_key = ?,
            last_ingested_at = ?
        WHERE id = ?
        """,
        (
            source_path,
            source_kind,
            source_fingerprint,
            parser_cache_key,
            ingested_at,
            session_id,
        ),
    )


def replace_session(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    session_data: dict,
    source_path: str,
    source_kind: str,
    source_fingerprint: str,
    parser_cache_key: str,
    title: str,
    title_kind: str,
    summary: str,
    summary_kind: str,
    ingested_at: str,
) -> None:
    """Replace one session row and all nested turns/blocks atomically."""
    meta = session_data["meta"]
    usage = meta.get("usage") or {}

    conn.execute(
        """
        INSERT INTO sessions (
            id,
            source,
            source_kind,
            source_path,
            source_fingerprint,
            parser_cache_key,
            slug,
            source_title,
            title,
            title_kind,
            summary,
            summary_kind,
            project,
            cwd,
            git_branch,
            model,
            start_ts,
            end_ts,
            turn_count,
            resume_cmd,
            input_tokens,
            output_tokens,
            cache_read_input_tokens,
            cache_creation_input_tokens,
            computer,
            created_at,
            updated_at,
            last_ingested_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            source = excluded.source,
            source_kind = excluded.source_kind,
            source_path = excluded.source_path,
            source_fingerprint = excluded.source_fingerprint,
            parser_cache_key = excluded.parser_cache_key,
            slug = excluded.slug,
            source_title = excluded.source_title,
            title = excluded.title,
            title_kind = excluded.title_kind,
            summary = excluded.summary,
            summary_kind = excluded.summary_kind,
            project = excluded.project,
            cwd = excluded.cwd,
            git_branch = excluded.git_branch,
            model = excluded.model,
            start_ts = excluded.start_ts,
            end_ts = excluded.end_ts,
            turn_count = excluded.turn_count,
            resume_cmd = excluded.resume_cmd,
            input_tokens = excluded.input_tokens,
            output_tokens = excluded.output_tokens,
            cache_read_input_tokens = excluded.cache_read_input_tokens,
            cache_creation_input_tokens = excluded.cache_creation_input_tokens,
            computer = excluded.computer,
            updated_at = excluded.updated_at,
            last_ingested_at = excluded.last_ingested_at
        """,
        (
            session_id,
            meta.get("source", ""),
            source_kind,
            source_path,
            source_fingerprint,
            parser_cache_key,
            meta.get("slug"),
            meta.get("title"),
            title,
            title_kind,
            summary,
            summary_kind,
            meta.get("project") or "",
            meta.get("cwd") or "",
            meta.get("git_branch") or "",
            meta.get("model") or "",
            meta.get("start_ts"),
            meta.get("end_ts"),
            int(meta.get("turn_count") or 0),
            meta.get("resume_cmd") or "",
            int(usage.get("input_tokens") or 0),
            int(usage.get("output_tokens") or 0),
            int(usage.get("cache_read_input_tokens") or 0),
            int(usage.get("cache_creation_input_tokens") or 0),
            meta.get("computer"),
            ingested_at,
            ingested_at,
            ingested_at,
        ),
    )

    conn.execute("DELETE FROM session_turns WHERE session_id = ?", (session_id,))

    for turn in session_data.get("turns") or []:
        turn_index = int(turn.get("index") or 0)
        conn.execute(
            """
            INSERT INTO session_turns(session_id, turn_index, timestamp, user_text)
            VALUES (?, ?, ?, ?)
            """,
            (
                session_id,
                turn_index,
                turn.get("timestamp"),
                turn.get("user_text"),
            ),
        )

        for block_index, block in enumerate(turn.get("blocks") or []):
            conn.execute(
                """
                INSERT INTO session_blocks(
                    session_id,
                    turn_index,
                    block_index,
                    type,
                    content,
                    name,
                    summary,
                    description,
                    agent_type,
                    final_output
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    turn_index,
                    block_index,
                    block.get("type", ""),
                    block.get("content"),
                    block.get("name"),
                    block.get("summary"),
                    block.get("description"),
                    block.get("agent_type"),
                    block.get("final_output"),
                ),
            )


def prune_missing_sessions(conn: sqlite3.Connection, session_ids: set[str]) -> int:
    """Delete sessions missing from the most recent full refresh."""
    if not session_ids:
        cursor = conn.execute("DELETE FROM sessions")
        return int(cursor.rowcount if cursor.rowcount is not None else 0)

    placeholders = ",".join("?" for _ in session_ids)
    cursor = conn.execute(
        f"DELETE FROM sessions WHERE id NOT IN ({placeholders})",
        tuple(sorted(session_ids)),
    )
    return int(cursor.rowcount if cursor.rowcount is not None else 0)
