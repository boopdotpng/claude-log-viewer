# claude-log-viewer

This repo is a small Astro server app sitting on top of a local SQLite session runtime.

The supported workflow is:

1. Parse local Claude, Codex, and OpenCode sessions into `generated/parsed/sessions.sqlite`
2. Build the Astro server bundle into `dist/`
3. Serve that bundle, which reads the SQLite runtime at request time
4. Optionally keep the runtime fresh with the live watcher

## Main entrypoints

- `scripts/refresh_parsed.sh`: parse all supported sources into the runtime DB
- `scripts/watch_live.sh`: refresh the runtime DB as local session files change
- `scripts/serve_dist.sh`: serve the Astro server bundle from `dist/server/entry.mjs`
- `scripts/install_user_systemd.sh`: render and install the user-level watcher and web services
- `scripts/uninstall_user_systemd.sh`: remove the user-level watcher/web services and env file
- `scripts/session_database.py`: defines the canonical SQLite schema
- `src/lib/runtime-sessions.ts`: runtime loader for sessions, turns, and blocks
- `src/pages/index.astro`: session list homepage
- `src/pages/session/[id].astro`: individual session viewer

## Run modes

There are two supported ways to run the app:

- `dev`: run the Astro dev server while reading the local SQLite runtime DB
- `installed prod`: install user-level `systemd` services for the watcher and web server

There is no separate supported "manual prod" mode in the docs anymore. If you have the services installed, use the deploy script to roll out code and parser changes.

## Dev

```bash
bun install
./scripts/refresh_parsed.sh
bun run dev
```

There is no markdown export step and no Codex title-generation pass in the supported flow. Titles and summaries are inferred locally from the parsed transcript and stored on the session row.

## Runtime layout

`scripts/refresh_parsed.sh` writes:

- `generated/parsed/sessions.sqlite`

The SQLite database contains:

- `sessions`: one row per session with list/detail metadata and token counts
- `session_turns`: ordered user turns
- `session_blocks`: ordered assistant/thinking/tool blocks per turn
- `session_list_items`: convenience view for the index page
- `app_meta`: ingest metadata like schema version and last run time

## Installed Prod

For a local-only, home-network, or Tailscale setup, the repo supports a small user-level `systemd` deployment that:

1. runs `scripts/watch_live.sh` to refresh parsed data when local session sources change
2. serves the Astro runtime from `dist/server/entry.mjs`

Install it with:

```bash
bun install
./scripts/refresh_parsed.sh
bun run build
./scripts/install_user_systemd.sh
```

To deploy updates after UI, backend, parser, or schema changes:

```bash
./scripts/deploy_user_systemd.sh
```

That script:

- rebuilds the Astro server bundle
- refreshes the SQLite runtime database
- restarts the watcher and web services

To remove everything created by the installer and reset for another test run:

```bash
./scripts/uninstall_user_systemd.sh
```

The installer renders and installs:

- `~/.config/systemd/user/claude-log-viewer-watch.service`
- `~/.config/systemd/user/claude-log-viewer-web.service`
- `~/.config/claude-log-viewer/claude-log-viewer.env`

Defaults:

- bind address: `127.0.0.1`
- port: `4311`

Set `CLAUDE_LOG_VIEWER_BIND=0.0.0.0` in the env file only if you intentionally want LAN exposure.

Useful commands:

```bash
systemctl --user status claude-log-viewer-watch.service
systemctl --user status claude-log-viewer-web.service
journalctl --user -u claude-log-viewer-watch.service -n 100 --no-pager
journalctl --user -u claude-log-viewer-web.service -n 100 --no-pager
```

## What Needs Rebuilding

- If you change Astro pages, layouts, or server code, run `bun run build` before restarting the web service.
- If you change the parser or SQLite schema, run `./scripts/refresh_parsed.sh` so the runtime DB is regenerated or migrated.
- `./scripts/deploy_user_systemd.sh` does both, so it is the normal update path for an installed deployment.

The SQLite schema is defined in [scripts/session_database.py](/home/boop/web/claude-log-viewer/scripts/session_database.py:1).

## Installer Direction

The current installer is intentionally small and env-file-based. A future interactive installer should stay on that path rather than asking for a sudo password directly or reintroducing export/build wrappers.

Recommended prompts for a future installer:

- repo path to serve and watch
- which providers to enable: Claude, Codex, OpenCode, imported archives
- whether to build the Astro bundle during install
- runtime DB path if it should live outside the repo
- Claude source directory
- Codex search root and max depth
- OpenCode SQLite database path
- install mode: user `systemd`, system `systemd`, or manual/no service
- service name or service-name prefix if custom naming is needed
- bind address, with `127.0.0.1` as the safe default
- port
- whether to enable follow-up actions
- whether to enable and start the watcher service
- whether to enable and start the web service

If system-level installation is added later, let `sudo` handle authentication in the terminal instead of prompting for the password inside the script.
