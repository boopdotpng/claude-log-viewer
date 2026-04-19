# claude-log-viewer

A small Astro + SQLite web app that indexes and browses your local Claude,
Codex, and OpenCode sessions in one place.

## Install

Requires `node`, `uv`, `systemctl` (user), `inotifywait`, and either `bun`
or `npm`.

```bash
git clone <this repo>
cd claude-log-viewer
./install.sh
```

The installer asks three things — which providers to enable, the bind
address, and the port — then parses your sessions into SQLite, builds the
Astro bundle, and installs the two user `systemd` services. When it's
done, open `http://localhost:4311` (or whatever port you chose).

Rerun `./install.sh` any time to update after pulling new code. To tear
everything down and reset to a fresh clone:

```bash
./uninstall.sh
```

`uninstall.sh` removes the env file, the systemd units, and the
repo-local `dist/`, `generated/parsed/`, and `node_modules/`. Pass
`--keep-node-modules` to skip the last one.

## Dev

```bash
bun install
bun run dev
```

`bun run dev` starts Astro in hot-reload mode and runs the SQLite watcher
in parallel, so provider changes and parser code changes reparse
automatically. The dev server binds to `0.0.0.0`, reachable via
`localhost` or your Tailscale/LAN IP.

## How it works

`bin/refresh-runtime.sh` writes `generated/parsed/sessions.sqlite`, which
holds:

- `sessions` — list/detail metadata and token counts per session
- `session_turns` — ordered user turns
- `session_blocks` — ordered assistant/thinking/tool blocks per turn
- `session_list_items` — convenience view for the index page
- `app_meta` — schema version and last run time

The Astro server bundle at `dist/server/entry.mjs` reads that DB at
request time. The two user services are:

- `claude-log-viewer-watch.service` — reparses when session files change
- `claude-log-viewer-web.service` — serves the Astro bundle

Useful commands:

```bash
systemctl --user status claude-log-viewer-web.service
systemctl --user status claude-log-viewer-watch.service
journalctl --user -u claude-log-viewer-web.service -n 100 --no-pager
```

Schema lives in [session_database.py](python/claude_log_viewer/session_database.py).
