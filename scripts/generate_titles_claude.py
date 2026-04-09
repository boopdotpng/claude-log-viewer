#!/usr/bin/env python3
"""Generate titles and summaries using claude -p (Sonnet), 15 concurrent workers."""

import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

DATA_DIR = Path("/home/boop/web/claude-log-viewer/public/data")
BATCH_SIZE = 20
MAX_WORKERS = 15
MODEL = "claude-sonnet-4-6"


def extract_context(session_path: Path) -> str | None:
    with open(session_path) as f:
        data = json.load(f)
    turns = data.get("turns", [])
    if not turns:
        return None
    texts = []
    char_budget = 1000
    for turn in turns[:6]:
        user_text = turn.get("user_text")
        if not user_text:
            continue
        texts.append(f"[human]: {user_text[:300]}")
        char_budget -= len(texts[-1])
        # grab first text block from assistant as extra context
        for block in turn.get("blocks", []):
            if block.get("type") == "text" and block.get("content"):
                snippet = block["content"][:150]
                texts.append(f"[assistant]: {snippet}")
                char_budget -= len(texts[-1])
                break
        if char_budget <= 0:
            break
    return "\n".join(texts) if texts else None


SYSTEM_PROMPT = """\
You generate titles and summaries for Claude Code sessions (conversations between a developer and an AI coding assistant).

Rules:
- Title: 3-8 words describing the TASK, not the process. Good: "Fix JWT auth expiry bug". Bad: "User asks about JWT tokens".
- Summary: 1-2 natural sentences describing what was worked on. Write in active voice about the work itself, e.g. "Debugging a JWT token expiry issue in the auth API" or "Adding a grid layout to the session list homepage". Never start with "User asks" or "The user requests". Describe the work, not the request.
- Output ONLY a JSON array. No markdown fences, no explanation.

Example output:
[{"id":"abc","title":"Fix JWT auth expiry bug","summary":"Debugging a JWT token expiry issue causing 401 errors in the auth API middleware."}]
"""


def generate_batch(batch_num: int, items: list[dict]) -> tuple[int, list[dict]]:
    """Generate titles+summaries for a batch. Returns (batch_num, results)."""
    sections = []
    for idx, item in enumerate(items, 1):
        sections.append(f'[{idx}] id={item["id"]}\n{item["context"]}')
    conversations_block = "\n\n".join(sections)

    prompt = f"Generate a title and summary for each conversation below.\n\nConversations:\n\n{conversations_block}\n\nJSON array (all {len(items)} items):"

    try:
        result = subprocess.run(
            ["claude", "-p", "--model", MODEL, "--output-format", "text",
             "--system-prompt", SYSTEM_PROMPT, "--no-session-persistence"],
            input=prompt,
            capture_output=True,
            text=True,
            timeout=120,
        )
        raw = result.stdout.strip() if result.returncode == 0 else ""
    except subprocess.TimeoutExpired:
        raw = ""

    if not raw:
        return batch_num, []

    results = []
    try:
        match = re.search(r'\[[\s\S]*\]', raw)
        if match:
            parsed = json.loads(match.group(0))
            for entry in parsed:
                sid = str(entry.get("id", "")).strip()
                title = str(entry.get("title", "")).strip().strip('"\'').rstrip(".")
                summary = str(entry.get("summary", "")).strip().strip('"\'')
                if sid and title and summary:
                    results.append({"id": sid, "title": title, "summary": summary})
    except (json.JSONDecodeError, AttributeError, TypeError):
        pass

    return batch_num, results


def main():
    index_path = DATA_DIR / "index.json"
    sessions_dir = DATA_DIR / "sessions"

    with open(index_path) as f:
        index = json.load(f)

    sessions = index["sessions"]
    meta_by_id = {s["id"]: s for s in sessions}
    to_process = [
        s
        for s in sessions
        if s.get("needs_title_generation")
        and (not s.get("title") or not s.get("summary"))
    ]

    print(f"{len(to_process)} sessions need titles/summaries")
    if not to_process:
        return

    items = []
    for meta in to_process:
        sid = meta["id"]
        session_path = sessions_dir / f"{sid}.json"
        if not session_path.exists():
            continue
        context = extract_context(session_path)
        if context:
            items.append({"id": sid, "context": context})

    # Split into batches
    batches = []
    for i in range(0, len(items), BATCH_SIZE):
        batches.append(items[i:i + BATCH_SIZE])

    print(f"Processing {len(items)} sessions in {len(batches)} batches, {MAX_WORKERS} concurrent workers via {MODEL}...")
    t0 = time.time()
    updated = 0
    done = 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(generate_batch, i, batch): (i, batch)
            for i, batch in enumerate(batches, 1)
        }
        for future in as_completed(futures):
            batch_num, results = future.result()
            batch = futures[future][1]
            done += 1
            print(f"  [{done}/{len(batches)}] batch {batch_num}: {len(results)}/{len(batch)} ok")

            for r in results:
                sid = r["id"]
                meta = meta_by_id.get(sid)
                if not meta:
                    continue
                title = r.get("title", "")
                summary = r.get("summary", "")
                if len(title) < 3 or len(summary) < 5:
                    continue

                meta["title"] = title
                meta["summary"] = summary
                meta["needs_title_generation"] = False

                session_path = sessions_dir / f"{sid}.json"
                with open(session_path) as f:
                    session_data = json.load(f)
                session_data["meta"]["title"] = title
                session_data["meta"]["summary"] = summary
                session_data["meta"]["needs_title_generation"] = False
                with open(session_path, "w") as f:
                    json.dump(session_data, f, ensure_ascii=False, separators=(",", ":"))
                updated += 1

    with open(index_path, "w") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    print(f"\nDone: {updated}/{len(items)} updated in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
