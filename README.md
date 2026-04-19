# claude-log-viewer

This repo is a small Astro server app sitting on top of a local SQLite session runtime.

The supported workflow is:

1. Parse local Claude, Codex, and OpenCode sessions into `generated/parsed/sessions.sqlite`
2. Build the Astro server bundle into `dist/`
3. Serve that bundle, which reads the SQLite runtime at request time
4. Optionally keep the runtime fresh with the live watcher

## Public entrypoints

- `bun run dev`: local development, with Astro hot reload and live SQLite refreshes when parser logic or provider session files change
- `./install.sh`: fresh-clone install or update path for the installed production deployment
- `./uninstall.sh`: remove the installed user services and env file so you can test the installer again

## Run modes

There are two supported ways to run the app:

- `dev`: run the Astro dev server while reading the local SQLite runtime DB
- `installed prod`: install user-level `systemd` services for the watcher and web server

There is no separate supported "manual prod" mode in the docs anymore. If you have the services installed, use the deploy script to roll out code and parser changes.

## Dev

```bash
bun install
bun run dev
```

`bun run dev` now does the dev orchestration for you:

- starts the SQLite watcher so provider changes and parser code changes rerun the parse step
- starts Astro dev mode, which handles UI rebuilds and reloads automatically

The dev server binds to `0.0.0.0`, so you can open it from the same machine via `localhost` and from another device over your Tailscale IP.

There is no markdown export step and no Codex title-generation pass in the supported flow. Titles and summaries are inferred locally from the parsed transcript and stored on the session row.

## Runtime layout

`bin/refresh-runtime.sh` writes:

- `generated/parsed/sessions.sqlite`

The SQLite database contains:

- `sessions`: one row per session with list/detail metadata and token counts
- `session_turns`: ordered user turns
- `session_blocks`: ordered assistant/thinking/tool blocks per turn
- `session_list_items`: convenience view for the index page
- `app_meta`: ingest metadata like schema version and last run time

## Installed Prod

For a local-only, home-network, or Tailscale setup, the repo supports a small user-level `systemd` deployment that:

1. runs `bin/watch-runtime.sh` to refresh parsed data when local session sources change
2. serves the Astro runtime from `dist/server/entry.mjs`

Install or update it with:

```bash
./install.sh
```

Rerunning `./install.sh` is also the supported update path after UI, parser, backend, or schema changes. It rewrites the config, refreshes the SQLite runtime, rebuilds the Astro bundle, and restarts the installed services if you choose the `systemd` option.

To remove everything created by the installer and reset for another test run:

```bash
./uninstall.sh
```

The installer writes:

- `~/.config/claude-log-viewer/claude-log-viewer.env`

If you choose the `systemd` option, it also renders and installs:

- `~/.config/systemd/user/claude-log-viewer-watch.service`
- `~/.config/systemd/user/claude-log-viewer-web.service`

Defaults:

- bind address: `0.0.0.0`
- port: `4311`
- providers enabled: Claude, Codex, OpenCode

That means the installed app is reachable from the same machine via `localhost` and from other devices over your Tailscale/LAN IP unless your firewall blocks it.

The installer prompts for:

- bind mode: `127.0.0.1` or `0.0.0.0`
- which providers to enable
- the production port
- whether to install or update the user `systemd` services

Useful commands:

```bash
systemctl --user status claude-log-viewer-watch.service
systemctl --user status claude-log-viewer-web.service
journalctl --user -u claude-log-viewer-watch.service -n 100 --no-pager
journalctl --user -u claude-log-viewer-web.service -n 100 --no-pager
```

## What Needs Rebuilding

- In dev, `bun run dev` handles the normal local loop: Astro hot reload covers UI changes, and the watcher reruns the parser when parser logic or provider session files change.
- In installed prod, rerun `./install.sh` after UI, parser, or schema changes so the build and services pick up the new files.

The SQLite schema is defined in [session_database.py](/home/boop/web/claude-log-viewer/python/claude_log_viewer/session_database.py:1).
