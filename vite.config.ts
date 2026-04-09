import { spawn } from "node:child_process";
import type { IncomingMessage, ServerResponse } from "node:http";
import { homedir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";

const projectRoot = fileURLToPath(new URL(".", import.meta.url));
const localComputer = process.env.CLAUDE_LOG_VIEWER_COMPUTER ?? "tens";
const claudeDir =
  process.env.CLAUDE_LOG_VIEWER_CLAUDE_DIR ??
  path.join(homedir(), ".claude", "projects");
const codexDir =
  process.env.CLAUDE_LOG_VIEWER_CODEX_DIR ??
  path.join(homedir(), ".codex", "sessions");
const importsDir =
  process.env.CLAUDE_LOG_VIEWER_IMPORTS_DIR ??
  path.join(projectRoot, "imports");
const dataDir =
  process.env.CLAUDE_LOG_VIEWER_DATA_DIR ??
  path.join(projectRoot, "public", "data");

async function readJsonBody(req: IncomingMessage): Promise<Record<string, unknown>> {
  const chunks: Buffer[] = [];

  for await (const chunk of req) {
    chunks.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk));
  }

  if (chunks.length === 0) {
    return {};
  }

  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf-8"));
  } catch {
    throw new Error("Request body must be valid JSON");
  }
}

function sendJson(
  res: ServerResponse,
  statusCode: number,
  payload: Record<string, unknown>
) {
  res.statusCode = statusCode;
  res.setHeader("Content-Type", "application/json");
  res.end(JSON.stringify(payload));
}

async function runDeleteSession(
  sessionId: string,
  computer: string | null,
  source: string | null
): Promise<Record<string, unknown>> {
  return await new Promise((resolve, reject) => {
    const args = [
      "run",
      "python",
      "scripts/delete_session.py",
      "--session-id",
      sessionId,
      "--local-computer",
      localComputer,
      "--claude-dir",
      claudeDir,
      "--codex-dir",
      codexDir,
      "--imports-dir",
      importsDir,
      "--data-dir",
      dataDir,
    ];

    if (computer) {
      args.push("--computer", computer);
    }
    if (source) {
      args.push("--source", source);
    }

    const child = spawn("uv", args, {
      cwd: projectRoot,
      env: process.env,
      stdio: ["ignore", "pipe", "pipe"],
    });

    let stdout = "";
    let stderr = "";

    child.stdout.on("data", (chunk) => {
      stdout += chunk.toString();
    });
    child.stderr.on("data", (chunk) => {
      stderr += chunk.toString();
    });
    child.on("error", reject);
    child.on("close", (code) => {
      if (code !== 0) {
        reject(
          new Error(
            stderr.trim() || stdout.trim() || `delete_session.py failed with code ${code}`
          )
        );
        return;
      }

      try {
        resolve(JSON.parse(stdout));
      } catch {
        reject(new Error(`Unexpected delete_session.py output: ${stdout}`));
      }
    });
  });
}

function sessionDeletePlugin() {
  const handleRequest = async (
    req: IncomingMessage,
    res: ServerResponse,
    next: () => void
  ) => {
    const url = req.url?.split("?")[0];
    if (url !== "/api/sessions/delete") {
      next();
      return;
    }

    if (req.method !== "POST") {
      sendJson(res, 405, { ok: false, error: "Method not allowed" });
      return;
    }

    try {
      const body = await readJsonBody(req);
      const sessionId = String(body.sessionId ?? "").trim();
      const computer =
        typeof body.computer === "string" && body.computer.trim()
          ? body.computer.trim()
          : null;
      const source =
        typeof body.source === "string" && body.source.trim()
          ? body.source.trim()
          : null;

      if (!sessionId) {
        sendJson(res, 400, { ok: false, error: "sessionId is required" });
        return;
      }

      const result = await runDeleteSession(sessionId, computer, source);
      sendJson(res, 200, { ok: true, ...result });
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Failed to delete session";
      sendJson(res, 500, { ok: false, error: message });
    }
  };

  return {
    name: "session-delete-api",
    configureServer(server: { middlewares: { use: typeof handleRequest } }) {
      server.middlewares.use(handleRequest);
    },
    configurePreviewServer(server: { middlewares: { use: typeof handleRequest } }) {
      server.middlewares.use(handleRequest);
    },
  };
}

export default defineConfig({
  plugins: [svelte(), sessionDeletePlugin()],
  base: './',
  server: {
    port: 5173,
    open: true,
    headers: {
      'Cross-Origin-Opener-Policy': 'same-origin',
      'Cross-Origin-Embedder-Policy': 'credentialless',
    },
  },
  preview: {
    headers: {
      'Cross-Origin-Opener-Policy': 'same-origin',
      'Cross-Origin-Embedder-Policy': 'credentialless',
    },
  },
  optimizeDeps: {
    exclude: ['@xenova/transformers'],
  },
})
