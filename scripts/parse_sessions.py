#!/usr/bin/env python3
"""Parse Claude Code JSONL session logs into structured JSON for the viewer."""

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

# Message types to skip entirely
SKIP_TYPES = {"file-history-snapshot", "queue-operation", "last-prompt", "system", "attachment", "permission-mode"}


def decode_project_dir(dirname: str) -> str:
    """Decode Claude project directory name to filesystem path.

    E.g. '-home-boop-tenstorrent' -> '/home/boop/tenstorrent'
    Leading '-' becomes the first '/', all other '-' become '/'.
    """
    if dirname.startswith("-"):
        return "/" + dirname[1:].replace("-", "/")
    return dirname.replace("-", "/")


def tool_summary(tool_name: str, tool_input: dict) -> str:
    """Generate a human-readable summary string for a tool_use block."""
    if tool_name == "Bash":
        desc = tool_input.get("description")
        if desc:
            return desc
        cmd = tool_input.get("command", "")
        return cmd[:80]
    elif tool_name == "Read":
        return tool_input.get("file_path", "")
    elif tool_name == "Write":
        return tool_input.get("file_path", "")
    elif tool_name == "Edit":
        return tool_input.get("file_path", "")
    elif tool_name == "Glob":
        return tool_input.get("pattern", "")
    elif tool_name == "Grep":
        pattern = tool_input.get("pattern", "")
        path = tool_input.get("path", "")
        if path:
            return f'"{pattern}" in {path}'
        return f'"{pattern}"'
    elif tool_name == "Agent":
        return tool_input.get("description", "")
    else:
        raw = str(tool_input)
        return raw[:100]


def read_subagent_final_output(subagent_path: Path) -> str | None:
    """Read the last end_turn assistant message from a subagent JSONL file."""
    if not subagent_path.exists():
        return None
    try:
        with open(subagent_path, encoding="utf-8") as f:
            lines = f.readlines()
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("type") == "assistant":
                msg = obj.get("message", {})
                if msg.get("stop_reason") == "end_turn":
                    content = msg.get("content", [])
                    texts = [b.get("text", "") for b in content if b.get("type") == "text"]
                    return "\n\n".join(t for t in texts if t)
    except OSError:
        pass
    return None


def parse_session(jsonl_path: Path, project_dir: str) -> dict | None:
    """Parse a single session JSONL file and return (meta, turns) dict."""
    session_id = jsonl_path.stem  # filename without .jsonl extension

    # Read all lines
    raw_lines = []
    with open(jsonl_path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                raw_lines.append(obj)
            except json.JSONDecodeError:
                print(f"  WARNING: malformed JSON at {jsonl_path}:{lineno}, skipping line",
                      file=sys.stderr)

    if not raw_lines:
        return None

    # --- First pass: collect metadata (scan ALL lines) ---
    slug = None
    cwd = None
    model = None
    version = None
    git_branch = None
    start_ts = None
    end_ts = None
    usage_totals = {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_input_tokens": 0,
        "cache_creation_input_tokens": 0,
    }

    # Track last usage per message.id to deduplicate streaming chunks.
    # output_tokens accumulates across chunks; the last chunk has the final count.
    per_msg_usage: dict[str, dict] = {}

    for obj in raw_lines:
        # Collect slug from any line that has it
        if obj.get("slug") and not slug:
            slug = obj["slug"]

        # Timestamps
        ts = obj.get("timestamp")
        if ts:
            if start_ts is None or ts < start_ts:
                start_ts = ts
            if end_ts is None or ts > end_ts:
                end_ts = ts

        # cwd, version, gitBranch from non-skip types
        if obj.get("type") not in SKIP_TYPES:
            if obj.get("cwd") and not cwd:
                cwd = obj["cwd"]
            if obj.get("version") and not version:
                version = obj["version"]
            if obj.get("gitBranch") and not git_branch:
                git_branch = obj["gitBranch"]

        # model and token usage from assistant messages
        if obj.get("type") == "assistant":
            msg = obj.get("message", {})
            m = msg.get("model")
            if m and m != "<synthetic>" and not model:
                model = m
            msg_id = msg.get("id")
            usage = msg.get("usage")
            if msg_id and usage and isinstance(usage, dict):
                per_msg_usage[msg_id] = usage  # last chunk wins

    for usage in per_msg_usage.values():
        for field in usage_totals:
            usage_totals[field] += usage.get(field, 0) or 0

    # --- Build an index of tool_use_id -> agentId from user messages with toolUseResult ---
    # Also collect toolUseResult content indexed by tool_use_id for subagent final outputs
    # Structure: tool_use_id -> {agentId, agentType, content}
    tool_use_to_agent: dict[str, dict] = {}

    for obj in raw_lines:
        if obj.get("type") != "user":
            continue
        tur = obj.get("toolUseResult")
        if not tur or not isinstance(tur, dict):
            continue
        agent_id = tur.get("agentId")
        if not agent_id:
            continue
        # Get the tool_use_id from the message content
        content = obj.get("message", {}).get("content", [])
        if not isinstance(content, list):
            continue
        for block in content:
            if block.get("type") == "tool_result":
                tool_use_id = block.get("tool_use_id")
                if tool_use_id:
                    tool_use_to_agent[tool_use_id] = {
                        "agentId": agent_id,
                        "agentType": tur.get("agentType"),
                        "content": tur.get("content", []),
                    }

    # --- Second pass: filter and group assistant messages by message.id ---
    # Build ordered list of (message_id, [content_blocks...]) preserving first-occurrence order
    # Also build list of user-visible messages in order

    # message.id -> ordered list of content blocks
    assistant_groups: dict[str, list] = {}
    assistant_group_order: list[str] = []  # preserves first-occurrence order
    assistant_group_ts: dict[str, str] = {}  # message.id -> first timestamp

    user_turns_raw: list[dict] = []  # ordered list of processed user messages

    # Track which message.ids correspond to agent tool_use ids that have subagents
    # tool_use_id -> message_id of the assistant message containing that tool_use
    tool_use_id_to_msg_id: dict[str, str] = {}

    for obj in raw_lines:
        msg_type = obj.get("type")

        # Skip unwanted types
        if msg_type in SKIP_TYPES or msg_type == "progress":
            continue

        if msg_type == "user":
            # Skip isMeta messages
            if obj.get("isMeta"):
                continue

            content = obj.get("message", {}).get("content", "")

            # Check if purely tool_result with agentId -> subagent completion
            if isinstance(content, list):
                has_text = any(b.get("type") == "text" for b in content)
                all_tool_results = all(b.get("type") == "tool_result" for b in content)

                if all_tool_results and not has_text:
                    # Check if this is a subagent completion message
                    # (already handled in tool_use_to_agent index above)
                    # Skip as standalone turn
                    continue

                # Otherwise extract visible user text
                texts = [b.get("text", "") for b in content if b.get("type") == "text"]
                user_text = "\n".join(t for t in texts if t).strip()
                if user_text:
                    user_turns_raw.append({
                        "uuid": obj.get("uuid"),
                        "timestamp": obj.get("timestamp"),
                        "user_text": user_text,
                    })
            elif isinstance(content, str) and content.strip():
                user_turns_raw.append({
                    "uuid": obj.get("uuid"),
                    "timestamp": obj.get("timestamp"),
                    "user_text": content.strip(),
                })

        elif msg_type == "assistant":
            msg = obj.get("message", {})
            msg_id = msg.get("id")
            if not msg_id:
                continue

            content_blocks = msg.get("content", [])
            if not isinstance(content_blocks, list):
                continue

            if msg_id not in assistant_groups:
                assistant_groups[msg_id] = []
                assistant_group_order.append(msg_id)
                assistant_group_ts[msg_id] = obj.get("timestamp", "")

            for block in content_blocks:
                assistant_groups[msg_id].append(block)

                # Track tool_use_id -> msg_id mapping for agent blocks
                if block.get("type") == "tool_use":
                    tool_use_id_to_msg_id[block.get("id", "")] = msg_id

    # --- Build turn sequence ---
    # We need to interleave user messages with the assistant groups that follow each user message.
    # Strategy: go through the original line order, assign assistant message groups to the
    # user message they follow.

    # Build ordered sequence of "events": user messages and assistant message IDs
    # We use uuid-based ordering from the raw lines
    event_sequence: list[dict] = []
    seen_msg_ids: set[str] = set()
    seen_user_uuids: set[str] = set()

    for obj in raw_lines:
        msg_type = obj.get("type")

        if msg_type in SKIP_TYPES or msg_type == "progress":
            continue

        if msg_type == "user":
            if obj.get("isMeta"):
                continue
            content = obj.get("message", {}).get("content", "")
            if isinstance(content, list):
                has_text = any(b.get("type") == "text" for b in content)
                all_tool_results = all(b.get("type") == "tool_result" for b in content)
                if all_tool_results and not has_text:
                    continue
                texts = [b.get("text", "") for b in content if b.get("type") == "text"]
                user_text = "\n".join(t for t in texts if t).strip()
                if not user_text:
                    continue
            elif isinstance(content, str) and content.strip():
                user_text = content.strip()
            else:
                continue

            uuid = obj.get("uuid", "")
            if uuid not in seen_user_uuids:
                seen_user_uuids.add(uuid)
                event_sequence.append({
                    "kind": "user",
                    "uuid": uuid,
                    "timestamp": obj.get("timestamp"),
                    "user_text": user_text,
                })

        elif msg_type == "assistant":
            msg = obj.get("message", {})
            msg_id = msg.get("id")
            if msg_id and msg_id not in seen_msg_ids:
                seen_msg_ids.add(msg_id)
                event_sequence.append({
                    "kind": "assistant",
                    "msg_id": msg_id,
                    "timestamp": assistant_group_ts.get(msg_id, ""),
                })

    # --- Group events into turns ---
    turns = []
    current_user = None
    current_assistant_ids: list[str] = []

    def flush_turn():
        nonlocal current_user, current_assistant_ids
        if current_user is None:
            current_assistant_ids = []
            return

        blocks = []
        for msg_id in current_assistant_ids:
            content_blocks = assistant_groups.get(msg_id, [])
            for block in content_blocks:
                btype = block.get("type")

                if btype == "thinking":
                    text = block.get("thinking", "")
                    if text.strip():
                        blocks.append({"type": "thinking", "content": text})

                elif btype == "text":
                    text = block.get("text", "")
                    if text.strip():
                        blocks.append({"type": "text", "content": text})

                elif btype == "tool_use":
                    tool_name = block.get("name", "")
                    tool_input = block.get("input", {})
                    tool_id = block.get("id", "")
                    summary = tool_summary(tool_name, tool_input)

                    if tool_name == "Agent":
                        # Try to resolve subagent
                        agent_info = tool_use_to_agent.get(tool_id)
                        if agent_info:
                            agent_id = agent_info["agentId"]
                            agent_type = agent_info.get("agentType") or tool_input.get("subagent_type")
                            description = tool_input.get("description") or agent_info.get("description", "")

                            # Get final output: prefer subagent JSONL, fall back to toolUseResult.content
                            subagent_jsonl = (jsonl_path.parent /
                                             jsonl_path.stem /
                                             "subagents" /
                                             f"agent-{agent_id}.jsonl")
                            final_output = read_subagent_final_output(subagent_jsonl)

                            if final_output is None:
                                # Fall back to toolUseResult.content
                                content_list = agent_info.get("content", [])
                                texts = [b.get("text", "") for b in content_list if b.get("type") == "text"]
                                final_output = "\n\n".join(t for t in texts if t) or None

                            # Try to get richer description from meta.json
                            meta_path = (jsonl_path.parent /
                                        jsonl_path.stem /
                                        "subagents" /
                                        f"agent-{agent_id}.meta.json")
                            if meta_path.exists() and not description:
                                try:
                                    with open(meta_path, encoding="utf-8") as mf:
                                        meta = json.load(mf)
                                        description = meta.get("description", description)
                                        if not agent_type:
                                            agent_type = meta.get("agentType")
                                except (OSError, json.JSONDecodeError):
                                    pass

                            blocks.append({
                                "type": "subagent",
                                "description": description,
                                "agent_type": agent_type,
                                "final_output": final_output,
                            })
                        else:
                            # No subagent result found — emit as plain tool_use
                            blocks.append({
                                "type": "tool_use",
                                "name": tool_name,
                                "summary": summary,
                            })
                    else:
                        blocks.append({
                            "type": "tool_use",
                            "name": tool_name,
                            "summary": summary,
                        })

        turns.append({
            "index": len(turns),
            "timestamp": current_user["timestamp"],
            "user_text": current_user["user_text"],
            "blocks": blocks,
        })
        current_user = None
        current_assistant_ids = []

    for event in event_sequence:
        if event["kind"] == "user":
            # Flush previous turn if any
            flush_turn()
            current_user = event
        elif event["kind"] == "assistant":
            current_assistant_ids.append(event["msg_id"])

    # Flush final turn
    flush_turn()

    meta = {
        "id": session_id,
        "slug": slug,
        "project": project_dir,
        "cwd": cwd,
        "git_branch": git_branch,
        "model": model,
        "start_ts": start_ts,
        "end_ts": end_ts,
        "turn_count": len(turns),
        "resume_cmd": f"cd {cwd} && claude -r {session_id}" if cwd else f"claude -r {session_id}",
        "usage": usage_totals,
    }

    return {"meta": meta, "turns": turns}


def main():
    parser = argparse.ArgumentParser(description="Parse Claude Code session logs")
    parser.add_argument(
        "--claude-dir",
        default="~/.claude/projects",
        help="Claude projects directory (default: ~/.claude/projects)",
    )
    parser.add_argument(
        "--output",
        default="./public/data/",
        help="Output directory (default: ./public/data/)",
    )
    parser.add_argument(
        "--session-id",
        help="Parse single session by ID (for testing)",
    )
    args = parser.parse_args()

    claude_dir = Path(os.path.expanduser(args.claude_dir))
    output_dir = Path(args.output)

    if not claude_dir.exists():
        print(f"ERROR: Claude directory not found: {claude_dir}", file=sys.stderr)
        sys.exit(1)

    # Collect all JSONL files (skip subagents dirs)
    all_jsonl: list[tuple[Path, str]] = []  # (path, project_dir_decoded)

    for project_dir_path in sorted(claude_dir.iterdir()):
        if not project_dir_path.is_dir():
            continue
        project_decoded = decode_project_dir(project_dir_path.name)

        for jsonl_file in sorted(project_dir_path.glob("*.jsonl")):
            # Skip subagent files (they're inside session dirs, not in the project dir root)
            all_jsonl.append((jsonl_file, project_decoded))

    # Filter to single session if requested
    if args.session_id:
        all_jsonl = [(p, pd) for p, pd in all_jsonl if p.stem == args.session_id]
        if not all_jsonl:
            print(f"ERROR: Session {args.session_id} not found", file=sys.stderr)
            sys.exit(1)

    total = len(all_jsonl)
    print(f"Found {total} session files")

    # Create output directories
    sessions_output_dir = output_dir / "sessions"
    sessions_output_dir.mkdir(parents=True, exist_ok=True)

    all_metas = []
    processed = 0
    cached = 0
    skipped = 0

    for i, (jsonl_path, project_decoded) in enumerate(all_jsonl, 1):
        session_out = sessions_output_dir / f"{jsonl_path.stem}.json"

        # Cache: if output JSON exists and is newer than source JSONL, reuse it
        if session_out.exists() and session_out.stat().st_mtime >= jsonl_path.stat().st_mtime:
            try:
                with open(session_out, encoding="utf-8") as f:
                    existing = json.load(f)
                meta = existing.get("meta")
                if meta and meta.get("turn_count"):
                    all_metas.append(meta)
                    cached += 1
                    continue
            except (json.JSONDecodeError, OSError):
                pass  # re-parse on error

        if total > 1:
            print(f"Processing session {i}/{total}: {jsonl_path.stem}")

        try:
            result = parse_session(jsonl_path, project_decoded)
        except Exception as e:
            print(f"  ERROR parsing {jsonl_path}: {e}", file=sys.stderr)
            skipped += 1
            continue

        if result is None:
            print(f"  SKIP (empty): {jsonl_path.stem}")
            skipped += 1
            continue

        meta = result["meta"]
        if not meta.get("turn_count"):
            # Skip sessions with no turns
            print(f"  SKIP (no turns): {jsonl_path.stem}")
            skipped += 1
            continue

        # Write individual session file
        with open(session_out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, separators=(",", ":"))

        all_metas.append(meta)
        processed += 1

    # Sort sessions by start_ts descending
    all_metas.sort(key=lambda m: m.get("start_ts") or "", reverse=True)

    # Write index.json
    index = {
        "sessions": all_metas,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    index_out = output_dir / "index.json"
    with open(index_out, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    print(f"\nDone: {processed} parsed, {cached} cached, {skipped} skipped")
    print(f"Output: {output_dir}")


if __name__ == "__main__":
    main()
