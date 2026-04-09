#!/usr/bin/env python3
"""Delete a Claude or Codex session from its source logs and generated viewer data."""

from __future__ import annotations

import argparse
import json
import shutil
import struct
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path


class DeleteSessionError(RuntimeError):
    """Raised when a session cannot be deleted safely."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Delete a viewer session everywhere")
    parser.add_argument("--session-id", required=True, help="Session UUID")
    parser.add_argument(
        "--source",
        choices=("claude", "codex"),
        default=None,
        help="Optional explicit source type.",
    )
    parser.add_argument("--computer", default=None, help="Computer tag from session metadata")
    parser.add_argument("--local-computer", default="tens", help="Computer tag for this machine")
    parser.add_argument("--claude-dir", required=True, help="Local ~/.claude/projects directory")
    parser.add_argument(
        "--codex-dir",
        default="~/.codex/sessions",
        help="Local ~/.codex/sessions directory",
    )
    parser.add_argument(
        "--imports-dir",
        default=None,
        help="Directory containing imported tar.gz archives",
    )
    parser.add_argument("--data-dir", required=True, help="Directory containing public/data output")
    return parser.parse_args()


def load_index(index_path: Path) -> dict:
    if not index_path.exists():
        raise DeleteSessionError(f"Index not found: {index_path}")
    with open(index_path, encoding="utf-8") as f:
        return json.load(f)


def find_session_meta(index: dict, session_id: str) -> dict | None:
    for session in index.get("sessions", []):
        if session.get("id") == session_id:
            return session
    return None


def infer_source(session_meta: dict | None, explicit_source: str | None) -> str:
    if explicit_source in {"claude", "codex"}:
        return explicit_source
    if session_meta:
        source = session_meta.get("source")
        if source in {"claude", "codex"}:
            return source
        resume_cmd = session_meta.get("resume_cmd") or ""
        if "codex resume" in resume_cmd:
            return "codex"
    return "claude"


def delete_local_claude_session(claude_dir: Path, session_id: str) -> dict:
    matches = sorted(claude_dir.glob(f"*/{session_id}.jsonl"))
    if not matches:
        raise DeleteSessionError(
            f"Could not find local Claude source for session {session_id} in {claude_dir}"
        )

    removed_paths: list[str] = []
    for jsonl_path in matches:
        if jsonl_path.exists():
            jsonl_path.unlink()
            removed_paths.append(str(jsonl_path))

        session_dir = jsonl_path.with_suffix("")
        if session_dir.is_dir():
            shutil.rmtree(session_dir)
            removed_paths.append(str(session_dir))

    return {
        "source_kind": "local",
        "source_location": str(claude_dir),
        "removed_source_paths": removed_paths,
    }


def codex_file_matches_session(jsonl_path: Path, session_id: str) -> bool:
    if session_id in jsonl_path.name:
        return True

    try:
        with open(jsonl_path, encoding="utf-8") as f:
            for idx, line in enumerate(f):
                if idx > 40:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                payload = obj.get("payload", {})
                if obj.get("type") == "session_meta" and payload.get("id") == session_id:
                    return True
    except OSError:
        return False

    return False


def delete_local_codex_session(codex_dir: Path, session_id: str) -> dict:
    if not codex_dir.exists():
        raise DeleteSessionError(f"Codex sessions directory not found: {codex_dir}")

    matches = [
        jsonl_path
        for jsonl_path in sorted(codex_dir.rglob("*.jsonl"))
        if codex_file_matches_session(jsonl_path, session_id)
    ]
    if not matches:
        raise DeleteSessionError(
            f"Could not find local Codex source for session {session_id} in {codex_dir}"
        )

    removed_paths: list[str] = []
    for jsonl_path in matches:
        if jsonl_path.exists():
            jsonl_path.unlink()
            removed_paths.append(str(jsonl_path))

    return {
        "source_kind": "local",
        "source_location": str(codex_dir),
        "removed_source_paths": removed_paths,
    }


def ensure_safe_extract(archive: tarfile.TarFile, destination: Path) -> None:
    base = destination.resolve()
    for member in archive.getmembers():
        target = (destination / member.name).resolve()
        if not str(target).startswith(str(base)):
            raise DeleteSessionError(f"Refusing to extract unsafe archive member: {member.name}")
    archive.extractall(destination)


def rebuild_archive(source_dir: Path, archive_path: Path) -> None:
    with tempfile.NamedTemporaryFile(
        dir=archive_path.parent,
        prefix=f".{archive_path.stem}.",
        suffix=".tmp",
        delete=False,
    ) as tmp_file:
        temp_archive = Path(tmp_file.name)

    try:
        with tarfile.open(temp_archive, "w:gz") as tar:
            for child in sorted(source_dir.iterdir()):
                tar.add(child, arcname=child.name)
        temp_archive.replace(archive_path)
    finally:
        if temp_archive.exists():
            temp_archive.unlink()


def delete_imported_claude_session(imports_dir: Path, computer: str, session_id: str) -> dict:
    archive_path = imports_dir / f"{computer}.tar.gz"
    if not archive_path.exists():
        raise DeleteSessionError(f"Import archive not found: {archive_path}")

    with tempfile.TemporaryDirectory(dir=imports_dir) as temp_dir:
        temp_root = Path(temp_dir) / "archive"
        temp_root.mkdir(parents=True, exist_ok=True)

        with tarfile.open(archive_path, "r:gz") as archive:
            ensure_safe_extract(archive, temp_root)

        jsonl_matches = sorted(temp_root.rglob(f"{session_id}.jsonl"))
        dir_matches = sorted(
            [path for path in temp_root.rglob(session_id) if path.is_dir()],
            key=lambda path: len(path.parts),
            reverse=True,
        )

        removed_paths: list[str] = []
        for jsonl_path in jsonl_matches:
            jsonl_path.unlink()
            removed_paths.append(str(jsonl_path.relative_to(temp_root)))

        for session_dir in dir_matches:
            shutil.rmtree(session_dir)
            removed_paths.append(str(session_dir.relative_to(temp_root)))

        if not removed_paths:
            raise DeleteSessionError(
                f"Could not find session {session_id} in import archive {archive_path}"
            )

        rebuild_archive(temp_root, archive_path)

    extracted_cache = imports_dir / f".extracted-{computer}"
    if extracted_cache.exists():
        shutil.rmtree(extracted_cache)

    return {
        "source_kind": "import",
        "source_location": str(archive_path),
        "removed_source_paths": removed_paths,
    }


def update_index(index_path: Path, session_id: str) -> bool:
    index = load_index(index_path)
    original = index.get("sessions", [])
    filtered = [session for session in original if session.get("id") != session_id]
    removed = len(filtered) != len(original)
    index["sessions"] = filtered
    index["generated_at"] = datetime.now(timezone.utc).isoformat()
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
    return removed


def update_search_artifacts(search_dir: Path, session_id: str) -> dict:
    chunks_path = search_dir / "chunks.json"
    embeddings_path = search_dir / "embeddings.bin"
    result = {"removed_search_chunks": 0, "embeddings_reset": False}

    if not chunks_path.exists():
        if embeddings_path.exists():
            embeddings_path.unlink()
            result["embeddings_reset"] = True
        return result

    with open(chunks_path, encoding="utf-8") as f:
        chunks = json.load(f)

    keep_mask = [chunk.get("session_id") != session_id for chunk in chunks]
    removed_chunks = len(chunks) - sum(keep_mask)
    result["removed_search_chunks"] = removed_chunks

    if removed_chunks == 0:
        return result

    filtered_chunks = [chunk for chunk, keep in zip(chunks, keep_mask) if keep]
    with open(chunks_path, "w", encoding="utf-8") as f:
        json.dump(filtered_chunks, f, ensure_ascii=False, separators=(",", ":"))

    if not embeddings_path.exists():
        return result

    with open(embeddings_path, "rb") as f:
        header = f.read(8)
        if len(header) != 8:
            embeddings_path.unlink()
            result["embeddings_reset"] = True
            return result
        row_count, dims = struct.unpack("<II", header)
        payload = f.read()

    if row_count != len(chunks):
        embeddings_path.unlink()
        result["embeddings_reset"] = True
        return result

    row_bytes = dims * 4
    expected_payload = row_count * row_bytes
    if len(payload) != expected_payload:
        embeddings_path.unlink()
        result["embeddings_reset"] = True
        return result

    kept_rows = [
        payload[index * row_bytes:(index + 1) * row_bytes]
        for index, keep in enumerate(keep_mask)
        if keep
    ]

    with open(embeddings_path, "wb") as f:
        f.write(struct.pack("<II", len(kept_rows), dims))
        for row in kept_rows:
            f.write(row)

    return result


def delete_generated_session(data_dir: Path, session_id: str) -> dict:
    session_path = data_dir / "sessions" / f"{session_id}.json"
    removed_session_json = False
    if session_path.exists():
        session_path.unlink()
        removed_session_json = True

    removed_index_entry = update_index(data_dir / "index.json", session_id)
    search_result = update_search_artifacts(data_dir / "search", session_id)

    return {
        "removed_session_json": removed_session_json,
        "removed_index_entry": removed_index_entry,
        **search_result,
    }


def delete_claude_source(
    claude_dir: Path,
    imports_dir: Path | None,
    local_computer: str,
    session_id: str,
    computer: str | None,
) -> dict:
    if computer and computer != local_computer:
        if imports_dir is None:
            raise DeleteSessionError(
                f"Session {session_id} is tagged for {computer}, but no imports directory was provided"
            )
        return delete_imported_claude_session(imports_dir, computer, session_id)

    try:
        return delete_local_claude_session(claude_dir, session_id)
    except DeleteSessionError:
        if computer:
            raise

    if imports_dir is None:
        raise DeleteSessionError(f"Could not locate source files for session {session_id}")

    for archive_path in sorted(imports_dir.glob("*.tar.gz")):
        try:
            return delete_imported_claude_session(
                imports_dir, archive_path.name.removesuffix(".tar.gz"), session_id
            )
        except DeleteSessionError:
            continue

    raise DeleteSessionError(f"Could not locate source files for session {session_id}")


def main() -> None:
    args = parse_args()
    session_id = args.session_id.strip()
    claude_dir = Path(args.claude_dir).expanduser().resolve()
    codex_dir = Path(args.codex_dir).expanduser().resolve()
    imports_dir = (
        Path(args.imports_dir).expanduser().resolve() if args.imports_dir else None
    )
    data_dir = Path(args.data_dir).expanduser().resolve()

    index = load_index(data_dir / "index.json")
    session_meta = find_session_meta(index, session_id)
    computer = args.computer or (session_meta.get("computer") if session_meta else None)
    source = infer_source(session_meta, args.source)

    if source == "codex":
        source_result = delete_local_codex_session(codex_dir, session_id)
    else:
        source_result = delete_claude_source(
            claude_dir=claude_dir,
            imports_dir=imports_dir,
            local_computer=args.local_computer,
            session_id=session_id,
            computer=computer,
        )

    generated_result = delete_generated_session(data_dir, session_id)

    result = {
        "session_id": session_id,
        "source": source,
        "computer": computer,
        **source_result,
        **generated_result,
    }
    print(json.dumps(result))


if __name__ == "__main__":
    try:
        main()
    except DeleteSessionError as exc:
        raise SystemExit(str(exc))
