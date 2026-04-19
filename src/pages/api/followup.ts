import { execFile } from "node:child_process";
import { promisify } from "node:util";
import type { APIRoute } from "astro";
import {
  getRuntimeConfig,
  isFollowupEnabled,
  readRuntimeSession,
  renderTurn,
} from "../../lib/runtime-sessions";

const execFileAsync = promisify(execFile);

export const prerender = false;

type FollowupPayload = {
  sessionId?: string;
  prompt?: string;
};

async function runCommand(command: string, args: string[], cwd: string, extraEnv?: NodeJS.ProcessEnv) {
  return execFileAsync(command, args, {
    cwd,
    env: { ...process.env, ...extraEnv },
    maxBuffer: 10 * 1024 * 1024,
  });
}

export const POST: APIRoute = async ({ request }) => {
  let payload: FollowupPayload;
  try {
    payload = await request.json();
  } catch {
    return new Response(JSON.stringify({ error: "Invalid JSON body." }), {
      status: 400,
      headers: { "content-type": "application/json" },
    });
  }

  const sessionId = payload.sessionId?.trim();
  const prompt = payload.prompt?.trim();
  if (!sessionId || !prompt) {
    return new Response(JSON.stringify({ error: "Session id and prompt are required." }), {
      status: 400,
      headers: { "content-type": "application/json" },
    });
  }

  const runtime = getRuntimeConfig();
  if (!runtime.enableFollowup) {
    return new Response(JSON.stringify({ error: "Follow-ups are disabled for this deployment." }), {
      status: 403,
      headers: { "content-type": "application/json" },
    });
  }

  const existingSession = await readRuntimeSession(sessionId);
  if (!existingSession) {
    return new Response(JSON.stringify({ error: "Session not found." }), {
      status: 404,
      headers: { "content-type": "application/json" },
    });
  }

  if (!isFollowupEnabled(existingSession)) {
    return new Response(JSON.stringify({ error: "Follow-ups are not available for this session." }), {
      status: 400,
      headers: { "content-type": "application/json" },
    });
  }

  const cwd = existingSession.meta.cwd?.trim() || existingSession.meta.project?.trim() || runtime.repoRoot;
  const previousTurnCount = existingSession.turns.length;

  try {
    await runCommand(
      "codex",
      ["exec", "resume", sessionId, prompt, "--full-auto", "--skip-git-repo-check"],
      cwd,
    );

    const parseArgs = [
      "run",
      "python",
      "-m",
      "claude_log_viewer.parse_sessions",
      "--claude-dir",
      runtime.claudeDir,
      "--output",
      runtime.runtimeDb,
      "--session-id",
      sessionId,
      "--computer",
      runtime.computer,
      "--imports-dir",
      runtime.importsDir,
      "--codex-search-root",
      runtime.codexSearchRoot,
      "--codex-max-depth",
      runtime.codexMaxDepth,
      "--opencode-db",
      runtime.opencodeDb,
    ];

    await runCommand("uv", parseArgs, runtime.repoRoot, {
      PYTHONPATH: `${runtime.repoRoot}/python${process.env.PYTHONPATH ? `:${process.env.PYTHONPATH}` : ""}`,
    });
  } catch (error) {
    const details = error instanceof Error && "stderr" in error ? String((error as { stderr?: string }).stderr ?? "").trim() : "";
    return new Response(
      JSON.stringify({
        error: details || "Follow-up command failed.",
      }),
      {
        status: 500,
        headers: { "content-type": "application/json" },
      },
    );
  }

  const updatedSession = await readRuntimeSession(sessionId);
  if (!updatedSession) {
    return new Response(JSON.stringify({ error: "Session updated, but the runtime session record was not found." }), {
      status: 500,
      headers: { "content-type": "application/json" },
    });
  }

  const latestTurn = updatedSession.turns[updatedSession.turns.length - 1];
  const renderedTurn =
    updatedSession.turns.length > previousTurnCount && latestTurn
      ? await renderTurn(latestTurn)
      : null;

  return new Response(
    JSON.stringify({
      meta: updatedSession.meta,
      renderedTurn,
    }),
    {
      status: 200,
      headers: { "content-type": "application/json" },
    },
  );
};
