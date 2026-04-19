# claude-log-viewer

A small web app that indexes and browses your local coding-agent sessions
in one place.

## Supported providers

- **Claude** — reads `~/.claude/projects`
- **Codex** — reads Codex session files under `$HOME` (configurable)
- **OpenCode** — reads `~/.local/share/opencode/opencode.db`

Any combination of the three can be enabled at install time.

## Install

Requires `node`, `uv`, `systemctl` (user), `inotifywait`, and either `bun`
or `npm`.

```bash
git clone <this repo>
cd claude-log-viewer
./install.sh
```

The installer asks which providers to enable, the bind address, and the
port, then sets up two user `systemd` services. When it's done, open
`http://localhost:4311` (or whatever port you chose).

Rerun `./install.sh` any time to update after pulling new code.

## Uninstall

```bash
./uninstall.sh
```

Removes the env file, the systemd units, and the repo-local `dist/`,
`generated/parsed/`, and `node_modules/`. Pass `--keep-node-modules` to
skip the last one.
