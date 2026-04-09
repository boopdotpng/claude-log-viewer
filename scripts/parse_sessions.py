#!/usr/bin/env python3
"""Parse Claude and Codex JSONL session logs into structured JSON for the viewer."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path

# Message types to skip entirely
SKIP_TYPES = {"file-history-snapshot", "queue-operation", "last-prompt", "system", "attachment", "permission-mode"}
PARSER_CACHE_VERSION = "3"
CODEX_BOOTSTRAP_PREFIXES = (
    "# AGENTS.md instructions for ",
    "<environment_context>",
    "<user_shell_command>",
)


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


def parse_jsonish(value):
    """Best-effort decode for JSON tool arguments."""
    if isinstance(value, dict):
        return value
    if not isinstance(value, str) or not value.strip():
        return {}
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def summarize_patch_text(patch_text: str) -> str:
    """Return a compact summary for apply_patch input."""
    matches = re.findall(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", patch_text, flags=re.MULTILINE)
    if not matches:
        return "apply patch"
    if len(matches) == 1:
        return matches[0]
    preview = ", ".join(matches[:2])
    if len(matches) > 2:
        preview += f", +{len(matches) - 2} more"
    return preview


def codex_tool_summary(tool_name: str, raw_input) -> str:
    """Generate a human-readable summary string for a Codex tool call."""
    tool_input = parse_jsonish(raw_input)

    if tool_name == "exec_command":
        return tool_input.get("cmd", "")[:120] or "shell command"
    if tool_name == "write_stdin":
        session_id = tool_input.get("session_id")
        chars = tool_input.get("chars")
        if chars:
            chars = chars.replace("\n", "\\n")
            preview = chars[:80]
            return f"{preview} -> {session_id}" if session_id else preview
        return f"stdin -> {session_id}" if session_id else "write stdin"
    if tool_name == "apply_patch":
        if isinstance(raw_input, str):
            return summarize_patch_text(raw_input)
        return "apply patch"
    if tool_name == "spawn_agent":
        desc = tool_input.get("message", "")
        agent_type = tool_input.get("agent_type")
        if desc and agent_type:
            return f"{agent_type}: {desc[:100]}"
        if desc:
            return desc[:100]
        return agent_type or "spawn agent"
    if tool_name in {"wait_agent", "close_agent"}:
        target = tool_input.get("target") or tool_input.get("targets")
        return str(target)[:100] if target else tool_name.replace("_", " ")
    if tool_name == "update_plan":
        plan = tool_input.get("plan")
        if isinstance(plan, list) and plan:
            return f"{len(plan)} plan steps"
        explanation = tool_input.get("explanation", "")
        return explanation[:100] if explanation else "update plan"
    if tool_name == "parallel":
        tool_uses = tool_input.get("tool_uses")
        if isinstance(tool_uses, list) and tool_uses:
            return f"{len(tool_uses)} parallel tool calls"
        return "parallel tool calls"

    if tool_input:
        if "path" in tool_input:
            return str(tool_input["path"])[:100]
        if "query" in tool_input:
            return str(tool_input["query"])[:100]
        raw = json.dumps(tool_input, ensure_ascii=False)
        return raw[:100]

    if isinstance(raw_input, str) and raw_input.strip():
        return raw_input.strip()[:100]

    return tool_name.replace("_", " ")


def extract_codex_message_text(payload: dict) -> str:
    """Extract visible text from a Codex message payload."""
    texts = []
    for block in payload.get("content", []):
        if not isinstance(block, dict):
            continue
        if block.get("type") in {"output_text", "input_text"}:
            text = block.get("text", "")
            if text:
                texts.append(text)
    return "\n".join(t for t in texts if t).strip()


def extract_codex_reasoning(payload: dict) -> str | None:
    """Extract summarized reasoning text from a Codex reasoning payload."""
    summaries = payload.get("summary", [])
    texts = []
    if isinstance(summaries, list):
        for block in summaries:
            if not isinstance(block, dict):
                continue
            text = block.get("text")
            if text:
                texts.append(text)
    content = "\n".join(texts).strip()
    return content or None


def is_codex_bootstrap_text(text: str) -> bool:
    """Return True for injected setup/context messages that are not user turns."""
    stripped = text.strip()
    if not stripped:
        return True
    return stripped.startswith(CODEX_BOOTSTRAP_PREFIXES)


def peek_codex_session_header(jsonl_path: Path) -> tuple[str, str | None]:
    """Read a Codex session id and cwd without parsing the whole file."""
    session_id = jsonl_path.stem
    cwd = None
    try:
        with open(jsonl_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                payload = obj.get("payload", {})
                if obj.get("type") == "session_meta":
                    session_id = payload.get("id") or session_id
                    cwd = payload.get("cwd") or cwd
                    if session_id and cwd:
                        break
                elif obj.get("type") == "turn_context":
                    cwd = payload.get("cwd") or cwd
                    if cwd and session_id != jsonl_path.stem:
                        break
    except OSError:
        pass
    return session_id, cwd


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


def parse_claude_session(
    jsonl_path: Path,
    session_id: str,
    project_dir: str,
    computer: str | None = None,
) -> dict | None:
    """Parse a Claude session JSONL file and return viewer data."""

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
        "source": "claude",
        "project": project_dir,
        "cwd": cwd,
        "git_branch": git_branch,
        "model": model,
        "start_ts": start_ts,
        "end_ts": end_ts,
        "turn_count": len(turns),
        "resume_cmd": f"cd {cwd} && claude -r {session_id}" if cwd else f"claude -r {session_id}",
        "usage": usage_totals,
        "computer": computer,
    }

    return {"meta": meta, "turns": turns}


def parse_codex_session(
    jsonl_path: Path,
    session_id: str,
    project_dir: str,
    computer: str | None = None,
) -> dict | None:
    """Parse a Codex session JSONL file and return viewer data."""
    unique_session_id = session_id
    resume_session_id = session_id
    raw_lines = []
    with open(jsonl_path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                raw_lines.append(json.loads(line))
            except json.JSONDecodeError:
                print(
                    f"  WARNING: malformed JSON at {jsonl_path}:{lineno}, skipping line",
                    file=sys.stderr,
                )

    if not raw_lines:
        return None

    start_ts = None
    end_ts = None
    cwd = project_dir or None
    model = None
    usage_totals = {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_read_input_tokens": 0,
        "cache_creation_input_tokens": 0,
    }

    for obj in raw_lines:
        ts = obj.get("timestamp")
        if ts:
            if start_ts is None or ts < start_ts:
                start_ts = ts
            if end_ts is None or ts > end_ts:
                end_ts = ts

        payload = obj.get("payload", {})
        if obj.get("type") == "session_meta":
            resume_session_id = payload.get("id") or resume_session_id
            cwd = payload.get("cwd") or cwd
        elif obj.get("type") == "turn_context":
            cwd = payload.get("cwd") or cwd
            model = payload.get("model") or model
        elif obj.get("type") == "event_msg" and payload.get("type") == "token_count":
            info = payload.get("info") or {}
            totals = info.get("total_token_usage") or info.get("last_token_usage") or {}
            usage_totals["input_tokens"] = totals.get("input_tokens", 0) or 0
            usage_totals["output_tokens"] = totals.get("output_tokens", 0) or 0
            usage_totals["cache_read_input_tokens"] = totals.get("cached_input_tokens", 0) or 0

    use_event_user_messages = any(
        obj.get("type") == "event_msg"
        and obj.get("payload", {}).get("type") == "user_message"
        for obj in raw_lines
    )

    turns = []
    current_user = None
    current_blocks = []

    def flush_turn():
        nonlocal current_user, current_blocks
        if current_user is None:
            current_blocks = []
            return
        turns.append(
            {
                "index": len(turns),
                "timestamp": current_user["timestamp"],
                "user_text": current_user["user_text"],
                "blocks": current_blocks,
            }
        )
        current_user = None
        current_blocks = []

    def begin_turn(user_text: str, timestamp: str | None):
        nonlocal current_user, current_blocks
        flush_turn()
        current_user = {
            "timestamp": timestamp,
            "user_text": user_text,
        }
        current_blocks = []

    for obj in raw_lines:
        obj_type = obj.get("type")
        payload = obj.get("payload", {})

        if obj_type == "event_msg" and payload.get("type") == "user_message":
            user_text = (payload.get("message") or "").strip()
            if user_text:
                begin_turn(user_text, obj.get("timestamp"))
            continue

        if obj_type != "response_item":
            continue

        item_type = payload.get("type")
        if item_type == "message" and payload.get("role") == "user" and not use_event_user_messages:
            user_text = extract_codex_message_text(payload)
            if user_text and not is_codex_bootstrap_text(user_text):
                begin_turn(user_text, obj.get("timestamp"))
            continue

        if current_user is None:
            continue

        if item_type == "reasoning":
            reasoning = extract_codex_reasoning(payload)
            if reasoning:
                current_blocks.append({"type": "thinking", "content": reasoning})
        elif item_type == "message" and payload.get("role") == "assistant":
            text = extract_codex_message_text(payload)
            if text:
                current_blocks.append({"type": "text", "content": text})
        elif item_type in {"function_call", "custom_tool_call"}:
            raw_input = payload.get("arguments")
            if raw_input is None:
                raw_input = payload.get("input")
            current_blocks.append(
                {
                    "type": "tool_use",
                    "name": payload.get("name", ""),
                    "summary": codex_tool_summary(payload.get("name", ""), raw_input),
                }
            )

    flush_turn()

    effective_project = cwd or project_dir or ""
    meta = {
        "id": unique_session_id,
        "slug": None,
        "source": "codex",
        "project": effective_project,
        "cwd": cwd or "",
        "git_branch": "",
        "model": model or "",
        "start_ts": start_ts,
        "end_ts": end_ts,
        "turn_count": len(turns),
        "resume_cmd": (
            f"cd {cwd} && codex resume {resume_session_id}"
            if cwd else f"codex resume {resume_session_id}"
        ),
        "usage": usage_totals,
        "computer": computer,
    }

    return {"meta": meta, "turns": turns}


def parse_session(
    jsonl_path: Path,
    session_id: str,
    project_dir: str,
    computer: str | None,
    source_kind: str,
) -> dict | None:
    """Parse a session JSONL file using the correct source-specific parser."""
    if source_kind == "codex":
        return parse_codex_session(jsonl_path, session_id, project_dir, computer)
    return parse_claude_session(jsonl_path, session_id, project_dir, computer)


def collect_claude_jsonl_from_dir(
    projects_dir: Path,
    computer: str | None,
) -> list[tuple[Path, str, str, str | None, str]]:
    """Collect Claude JSONL files from a projects directory.

    Returns list of (jsonl_path, session_id, project_dir_decoded, computer_name, source_kind).
    """
    results: list[tuple[Path, str, str, str | None, str]] = []
    if not projects_dir.exists():
        return results
    for project_dir_path in sorted(projects_dir.iterdir()):
        if not project_dir_path.is_dir():
            continue
        project_decoded = decode_project_dir(project_dir_path.name)
        for jsonl_file in sorted(project_dir_path.glob("*.jsonl")):
            # Skip macOS resource fork files (AppleDouble)
            if jsonl_file.name.startswith("._"):
                continue
            results.append((jsonl_file, jsonl_file.stem, project_decoded, computer, "claude"))
    return results


def discover_codex_session_dirs(search_root: Path, max_depth: int) -> list[Path]:
    """Find local `.codex/sessions` directories under a search root up to max depth."""
    if not search_root.exists():
        return []

    results: set[Path] = set()

    def walk(current_dir: Path, depth: int) -> None:
        codex_sessions = current_dir / ".codex" / "sessions"
        if codex_sessions.is_dir():
            results.add(codex_sessions)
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


def collect_codex_jsonl(
    search_root: Path,
    max_depth: int,
    computer: str | None,
) -> list[tuple[Path, str, str, str | None, str]]:
    """Collect local Codex JSONL files from discovered `.codex/sessions` trees."""
    results: list[tuple[Path, str, str, str | None, str]] = []
    seen_paths: set[Path] = set()
    for sessions_dir in discover_codex_session_dirs(search_root, max_depth):
        for jsonl_file in sorted(sessions_dir.glob("*/*/*/*.jsonl")):
            if jsonl_file in seen_paths:
                continue
            seen_paths.add(jsonl_file)
            session_id, cwd = peek_codex_session_header(jsonl_file)
            project_dir = cwd or str(sessions_dir.parent.parent)
            results.append((jsonl_file, session_id, project_dir, computer, "codex"))
    return results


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
    parser.add_argument(
        "--computer",
        default=None,
        help="Computer name tag for local sessions (e.g. 'tens', 'mac')",
    )
    parser.add_argument(
        "--imports-dir",
        default=None,
        help="Directory containing .tar.gz archives from other computers. "
             "Archive filename (minus .tar.gz) is used as the computer name.",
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

    claude_dir = Path(os.path.expanduser(args.claude_dir))
    codex_search_root = Path(os.path.expanduser(args.codex_search_root))
    output_dir = Path(args.output)

    if not claude_dir.exists():
        print(f"ERROR: Claude directory not found: {claude_dir}", file=sys.stderr)
        sys.exit(1)

    # Collect all JSONL sources: (path, session_id, project, computer_name, source_kind)
    all_jsonl: list[tuple[Path, str, str, str | None, str]] = []

    # 1. Local Claude sessions
    all_jsonl.extend(collect_claude_jsonl_from_dir(claude_dir, args.computer))

    # 2. Local Codex sessions
    codex_jsonl = collect_codex_jsonl(codex_search_root, args.codex_max_depth, args.computer)
    all_jsonl.extend(codex_jsonl)
    if codex_jsonl:
        print(
            f"Found {len(codex_jsonl)} local Codex sessions under {codex_search_root} "
            f"(depth <= {args.codex_max_depth})"
        )

    # 3. Imported Claude archives
    if args.imports_dir:
        imports_path = Path(args.imports_dir)
        if imports_path.is_dir():
            for archive in sorted(imports_path.glob("*.tar.gz")):
                # Computer name = filename without .tar.gz
                comp_name = archive.name.removesuffix(".tar.gz")

                # Extract to a persistent cache dir next to the archive
                extract_dir = imports_path / f".extracted-{comp_name}"
                marker = extract_dir / ".extract_hash"
                archive_hash = hashlib.sha256(archive.read_bytes()).hexdigest()

                # Only re-extract if the archive changed
                needs_extract = True
                if marker.exists():
                    try:
                        if marker.read_text().strip() == archive_hash:
                            needs_extract = False
                    except OSError:
                        pass

                if needs_extract:
                    print(f"Extracting {archive.name} -> {extract_dir}")
                    if extract_dir.exists():
                        shutil.rmtree(extract_dir)
                    extract_dir.mkdir(parents=True)
                    with tarfile.open(archive, "r:gz") as tar:
                        tar.extractall(extract_dir)
                    marker.write_text(archive_hash)

                # The tar contains projects/ at the top level
                projects_subdir = extract_dir / "projects"
                if projects_subdir.is_dir():
                    all_jsonl.extend(collect_claude_jsonl_from_dir(projects_subdir, comp_name))
                else:
                    # Maybe the tar was created without the projects/ wrapper
                    all_jsonl.extend(collect_claude_jsonl_from_dir(extract_dir, comp_name))

                print(f"  {comp_name}: found sessions from {archive.name}")
        else:
            print(f"WARNING: imports dir not found: {imports_path}", file=sys.stderr)

    # Filter to single session if requested
    if args.session_id:
        all_jsonl = [
            (p, sid, project, computer, source_kind)
            for p, sid, project, computer, source_kind in all_jsonl
            if sid == args.session_id
        ]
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

    for i, (jsonl_path, session_id, project_decoded, computer, source_kind) in enumerate(all_jsonl, 1):
        session_out = sessions_output_dir / f"{session_id}.json"
        session_is_new = not session_out.exists()

        # Cache: reuse output if its stored hash matches the current JSONL hash
        # AND the computer tag matches (re-parse if computer tag changed)
        jsonl_hash = hashlib.sha256(jsonl_path.read_bytes()).hexdigest()
        cache_key = f"{PARSER_CACHE_VERSION}:{source_kind}:{jsonl_hash}:{computer or ''}"
        old_title = None
        old_summary = None
        old_needs_title_generation = False
        if session_out.exists():
            try:
                with open(session_out, encoding="utf-8") as f:
                    existing = json.load(f)
                meta = existing.get("meta")
                if meta and meta.get("turn_count") and existing.get("_hash") == cache_key:
                    all_metas.append(meta)
                    cached += 1
                    continue
                # Preserve title/summary from previous run (avoid re-generating via API)
                if meta:
                    old_title = meta.get("title")
                    old_summary = meta.get("summary")
                    old_needs_title_generation = bool(
                        meta.get("needs_title_generation")
                    )
            except (json.JSONDecodeError, OSError):
                pass  # re-parse on error

        if total > 1:
            print(f"Processing session {i}/{total}: {session_id}")

        try:
            result = parse_session(jsonl_path, session_id, project_decoded, computer, source_kind)
        except Exception as e:
            print(f"  ERROR parsing {jsonl_path}: {e}", file=sys.stderr)
            skipped += 1
            continue

        if result is None:
            print(f"  SKIP (empty): {session_id}")
            skipped += 1
            continue

        meta = result["meta"]
        if not meta.get("turn_count"):
            print(f"  SKIP (no turns): {session_id}")
            skipped += 1
            continue

        # Carry forward previously generated title/summary
        if old_title and not meta.get("title"):
            meta["title"] = old_title
        if old_summary and not meta.get("summary"):
            meta["summary"] = old_summary

        meta["needs_title_generation"] = bool(
            old_needs_title_generation
            or (session_is_new and (not meta.get("title") or not meta.get("summary")))
        )

        result["_hash"] = cache_key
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
