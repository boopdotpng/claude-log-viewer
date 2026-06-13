# Agent Notes

- This app is served in production by the user systemd service `claude-log-viewer-web.service`, which runs `bin/serve-runtime.sh` against the built Astro output at `dist/server/entry.mjs`.
- After frontend or server changes, run `bun run build` and then `systemctl --user restart claude-log-viewer-web.service` so the live viewer picks up the rebuilt `dist` bundle.
- The watcher service `claude-log-viewer-watch.service` refreshes parsed session data and usually does not need to be restarted for UI changes.
