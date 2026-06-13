import type { APIRoute } from "astro";
import {
  inferSessionTitle,
  readRuntimeSession,
  sessionToMarkdown,
} from "../../lib/runtime-sessions";

export const prerender = false;

function slugifyFilename(value: string): string {
  const slug = value
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/gu, "-")
    .replace(/^-+|-+$/gu, "")
    .slice(0, 72);

  return slug || "session";
}

export const GET: APIRoute = async ({ url }) => {
  const sessionId = url.searchParams.get("id")?.trim();
  if (!sessionId) {
    return new Response("Session id is required.", { status: 400 });
  }

  const session = await readRuntimeSession(sessionId);
  if (!session) {
    return new Response("Session not found.", { status: 404 });
  }

  const title = inferSessionTitle(session);
  const filename = `${slugifyFilename(title)}-${session.meta.id.slice(0, 8)}.md`;

  return new Response(sessionToMarkdown(session), {
    status: 200,
    headers: {
      "content-type": "text/markdown; charset=utf-8",
      "content-disposition": `attachment; filename="${filename}"`,
    },
  });
};
