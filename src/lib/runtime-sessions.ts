import { existsSync } from "node:fs";
import { homedir, hostname } from "node:os";
import { join, resolve } from "node:path";
import { DatabaseSync } from "node:sqlite";
import rehypeStringify from "rehype-stringify";
import remarkGfm from "remark-gfm";
import remarkParse from "remark-parse";
import remarkRehype from "remark-rehype";
import { unified } from "unified";

export type SessionUsage = {
  input_tokens: number;
  output_tokens: number;
  cache_read_input_tokens: number;
  cache_creation_input_tokens: number;
};

export type ParsedSessionMeta = {
  id: string;
  source: string;
  project?: string;
  cwd?: string;
  git_branch?: string;
  model?: string;
  start_ts?: string;
  end_ts?: string;
  turn_count?: number;
  resume_cmd?: string;
  usage: SessionUsage;
  computer?: string | null;
  title?: string;
  summary?: string;
  followup_supported?: boolean;
};

export type ParsedSessionBlock = {
  type: string;
  content?: string;
  name?: string;
  summary?: string;
};

export type ParsedSessionTurn = {
  index: number;
  timestamp?: string;
  user_text?: string;
  blocks?: ParsedSessionBlock[];
};

export type ParsedSessionRecord = {
  meta: ParsedSessionMeta;
  turns: ParsedSessionTurn[];
};

export type RuntimeSessionListItem = {
  id: string;
  source: string;
  title: string;
  summary: string;
  project: string;
  cwd: string;
  model: string;
  date: string;
  end_date: string;
  turn_count: number;
  usage: SessionUsage;
  resume_cmd: string;
  followup_supported: boolean;
};

export type RenderedTurn = {
  index: number;
  timestamp: string;
  userHtml: string | null;
  assistantHtml: string | null;
};

type RuntimeConfig = {
  repoRoot: string;
  runtimeDb: string;
  parsedDir: string;
  claudeDir: string;
  codexSearchRoot: string;
  codexMaxDepth: string;
  opencodeDb: string;
  importsDir: string;
  computer: string;
  enableFollowup: boolean;
};

type SessionRow = {
  id: string;
  source: string;
  title: string;
  summary: string;
  project: string;
  cwd: string;
  git_branch: string;
  model: string;
  start_ts: string;
  end_ts: string;
  turn_count: number;
  resume_cmd: string;
  input_tokens: number;
  output_tokens: number;
  cache_read_input_tokens: number;
  cache_creation_input_tokens: number;
  computer: string | null;
};

type TurnRow = {
  turn_index: number;
  timestamp: string | null;
  user_text: string | null;
};

type BlockRow = {
  turn_index: number;
  type: string;
  content: string | null;
  name: string | null;
  summary: string | null;
};

const REPO_ROOT = process.cwd();
const FILLER_RE = /^(let me |i'll |i will |now let me |looking at |checking |reading |searching )/i;
const FENCE_LANGUAGE_ALIASES: Record<string, string> = {
  tmux: "bash",
};

function expandHome(value: string): string {
  if (value === "~") {
    return homedir();
  }
  if (value.startsWith("~/")) {
    return join(homedir(), value.slice(2));
  }
  return value;
}

function resolveRepoPath(value: string): string {
  const expanded = expandHome(value);
  if (expanded.startsWith("/")) {
    return expanded;
  }
  return resolve(REPO_ROOT, expanded);
}

function parseBooleanFlag(value: string | undefined): boolean {
  if (!value) {
    return false;
  }

  switch (value.trim().toLowerCase()) {
    case "1":
    case "true":
    case "yes":
    case "on":
      return true;
    default:
      return false;
  }
}

function defaultComputerName(): string {
  const value = hostname().trim();
  if (!value) {
    return "local";
  }
  return value.split(".")[0] || "local";
}

export function getRuntimeConfig(): RuntimeConfig {
  const parsedDir = resolveRepoPath(process.env.CLAUDE_LOG_VIEWER_PARSED_DIR ?? "generated/parsed");
  const runtimeDb = resolveRepoPath(
    process.env.CLAUDE_LOG_VIEWER_RUNTIME_DB ?? join(parsedDir, "sessions.sqlite"),
  );

  return {
    repoRoot: REPO_ROOT,
    runtimeDb,
    parsedDir,
    claudeDir: expandHome(process.env.CLAUDE_LOG_VIEWER_CLAUDE_DIR ?? "~/.claude/projects"),
    codexSearchRoot: expandHome(process.env.CLAUDE_LOG_VIEWER_CODEX_SEARCH_ROOT ?? "~"),
    codexMaxDepth: process.env.CLAUDE_LOG_VIEWER_CODEX_MAX_DEPTH ?? "3",
    opencodeDb: expandHome(process.env.CLAUDE_LOG_VIEWER_OPENCODE_DB ?? "~/.local/share/opencode/opencode.db"),
    importsDir: resolveRepoPath(process.env.CLAUDE_LOG_VIEWER_IMPORTS_DIR ?? "imports"),
    computer: process.env.CLAUDE_LOG_VIEWER_COMPUTER ?? defaultComputerName(),
    enableFollowup: parseBooleanFlag(process.env.CLAUDE_LOG_VIEWER_ENABLE_FOLLOWUP),
  };
}

function openRuntimeDatabase(): DatabaseSync | null {
  const dbPath = getRuntimeConfig().runtimeDb;
  if (!existsSync(dbPath)) {
    return null;
  }

  const db = new DatabaseSync(dbPath, { readOnly: true });
  db.exec("PRAGMA query_only = ON");
  return db;
}

function normalizeFencedCodeLanguages(text: string): string {
  return text.replace(
    /^(?<indent>[ \t]*)```(?<lang>[^\s`]+)(?<suffix>[^\n]*)$/gmu,
    (...args) => {
      const match = args[0];
      const groups = args.at(-1) as { indent?: string; lang?: string; suffix?: string } | undefined;
      const indent = groups?.indent ?? "";
      const lang = groups?.lang ?? "";
      const suffix = groups?.suffix ?? "";
      const normalized = FENCE_LANGUAGE_ALIASES[lang.trim().toLowerCase()];
      if (!normalized) {
        return match;
      }
      return `${indent}\`\`\`${normalized}${suffix}`;
    },
  );
}

function cleanUserText(text: string): string {
  return text
    .replace(/<command-name>.*?<\/command-name>\s*/gs, "")
    .replace(/<command-message>.*?<\/command-message>\s*/gs, "")
    .replace(/<command-args>.*?<\/command-args>\s*/gs, "")
    .replace(/<(?:local-command-stdout|local-command-stderr)>.*?<\/(?:local-command-stdout|local-command-stderr)>\s*/gs, "")
    .trim();
}

function firstNonemptyLine(text: string): string | null {
  for (const line of text.split(/\r?\n/u)) {
    const stripped = line.trim();
    if (stripped) {
      return stripped;
    }
  }
  return null;
}

function isFiller(text: string): boolean {
  const stripped = text.trim();
  if (!stripped || stripped.includes("\n") || stripped.length > 150) {
    return false;
  }
  return FILLER_RE.test(stripped);
}

function cleanAssistantText(text: string): string {
  return normalizeFencedCodeLanguages(text).trim();
}

async function renderMarkdown(markdown: string): Promise<string | null> {
  const normalized = markdown.trim();
  if (!normalized) {
    return null;
  }

  const rendered = await unified()
    .use(remarkParse)
    .use(remarkGfm)
    .use(remarkRehype)
    .use(rehypeStringify)
    .process(normalized);

  const html = String(rendered).trim();
  return html || null;
}

function getAssistantMarkdown(turn: ParsedSessionTurn): string {
  return (turn.blocks ?? [])
    .filter((block) => block.type === "text" && block.content && !isFiller(block.content))
    .map((block) => cleanAssistantText(block.content ?? ""))
    .filter(Boolean)
    .join("\n\n");
}

export function getTurnUserMarkdown(turn: ParsedSessionTurn): string {
  return cleanUserText(turn.user_text ?? "");
}

export function getTurnAssistantMarkdown(turn: ParsedSessionTurn): string {
  return getAssistantMarkdown(turn);
}

function appendMarkdownSection(lines: string[], title: string, content: string) {
  const normalized = content.trim();
  if (!normalized) {
    return;
  }

  lines.push(`#### ${title}`, "", normalized, "");
}

export function sessionToMarkdown(session: ParsedSessionRecord): string {
  const title = inferSessionTitle(session).replace(/\s+/gu, " ").trim() || session.meta.id;
  const lines: string[] = [`# ${title}`, "", "## Metadata", ""];
  const metadata: Array<[string, string | number | undefined]> = [
    ["Session ID", session.meta.id],
    ["Source", session.meta.source],
    ["Model", session.meta.model],
    ["Project", session.meta.project],
    ["Working directory", session.meta.cwd],
    ["Git branch", session.meta.git_branch],
    ["Started", session.meta.start_ts],
    ["Ended", session.meta.end_ts],
    ["Turns", session.meta.turn_count ?? session.turns.length],
    ["Input tokens", session.meta.usage.input_tokens],
    ["Output tokens", session.meta.usage.output_tokens],
    ["Cache read tokens", session.meta.usage.cache_read_input_tokens],
    ["Cache creation tokens", session.meta.usage.cache_creation_input_tokens],
  ];

  for (const [label, value] of metadata) {
    if (value === undefined || value === "") {
      continue;
    }
    lines.push(`- **${label}:** ${value}`);
  }

  const summary = inferSessionSummary(session).trim();
  if (summary) {
    lines.push("", "## Summary", "", summary);
  }

  lines.push("", "## Transcript", "");
  for (const turn of session.turns ?? []) {
    const userMarkdown = getTurnUserMarkdown(turn);
    const assistantMarkdown = getTurnAssistantMarkdown(turn);
    if (!userMarkdown && !assistantMarkdown) {
      continue;
    }

    const timestamp = turn.timestamp ? ` - ${turn.timestamp}` : "";
    lines.push(`### Turn ${turn.index + 1}${timestamp}`, "");
    appendMarkdownSection(lines, "User", userMarkdown);
    appendMarkdownSection(lines, "Assistant", assistantMarkdown);
  }

  return `${lines.join("\n").replace(/\n{3,}/gu, "\n\n").trim()}\n`;
}

function usageFromRow(row: SessionRow): SessionUsage {
  return {
    input_tokens: row.input_tokens || 0,
    output_tokens: row.output_tokens || 0,
    cache_read_input_tokens: row.cache_read_input_tokens || 0,
    cache_creation_input_tokens: row.cache_creation_input_tokens || 0,
  };
}

function loadSessionRow(db: DatabaseSync, sessionId: string): SessionRow | null {
  const row = db
    .prepare(
      `
        SELECT
          id,
          source,
          title,
          summary,
          project,
          cwd,
          git_branch,
          model,
          start_ts,
          end_ts,
          turn_count,
          resume_cmd,
          input_tokens,
          output_tokens,
          cache_read_input_tokens,
          cache_creation_input_tokens,
          computer
        FROM sessions
        WHERE id = ?
      `,
    )
    .get(sessionId) as SessionRow | undefined;

  return row ?? null;
}

function loadTurns(db: DatabaseSync, sessionId: string): ParsedSessionTurn[] {
  const turns = db
    .prepare(
      `
        SELECT
          turn_index,
          timestamp,
          user_text
        FROM session_turns
        WHERE session_id = ?
        ORDER BY turn_index ASC
      `,
    )
    .all(sessionId) as TurnRow[];

  const blocks = db
    .prepare(
      `
        SELECT
          turn_index,
          type,
          content,
          name,
          summary
        FROM session_blocks
        WHERE session_id = ?
        ORDER BY turn_index ASC, block_index ASC
      `,
    )
    .all(sessionId) as BlockRow[];

  const blocksByTurn = new Map<number, ParsedSessionBlock[]>();
  for (const block of blocks) {
    const turnBlocks = blocksByTurn.get(block.turn_index) ?? [];
    turnBlocks.push({
      type: block.type,
      content: block.content ?? undefined,
      name: block.name ?? undefined,
      summary: block.summary ?? undefined,
    });
    blocksByTurn.set(block.turn_index, turnBlocks);
  }

  return turns.map((turn) => ({
    index: turn.turn_index,
    timestamp: turn.timestamp ?? undefined,
    user_text: turn.user_text ?? undefined,
    blocks: blocksByTurn.get(turn.turn_index) ?? [],
  }));
}

function normalizeSession(row: SessionRow, turns: ParsedSessionTurn[]): ParsedSessionRecord {
  return {
    meta: {
      id: row.id,
      source: row.source,
      project: row.project || undefined,
      cwd: row.cwd || undefined,
      git_branch: row.git_branch || undefined,
      model: row.model || undefined,
      start_ts: row.start_ts || undefined,
      end_ts: row.end_ts || row.start_ts || undefined,
      turn_count: row.turn_count || turns.length,
      resume_cmd: row.resume_cmd || undefined,
      usage: usageFromRow(row),
      computer: row.computer,
      title: row.title || undefined,
      summary: row.summary || undefined,
      followup_supported: Boolean(row.resume_cmd),
    },
    turns,
  };
}

export function inferSessionTitle(session: ParsedSessionRecord): string {
  const explicit = session.meta.title?.trim();
  if (explicit) {
    return explicit;
  }

  for (const turn of session.turns ?? []) {
    const line = firstNonemptyLine(cleanUserText(turn.user_text ?? ""));
    if (line && line !== "[Request interrupted by user]") {
      return line.slice(0, 120);
    }
  }

  return session.meta.id.slice(0, 8);
}

export function inferSessionSummary(session: ParsedSessionRecord): string {
  const explicit = session.meta.summary?.trim();
  if (explicit) {
    return explicit;
  }

  for (const turn of session.turns ?? []) {
    const content = getAssistantMarkdown(turn).trim();
    if (!content) {
      continue;
    }
    const line = firstNonemptyLine(content);
    if (line) {
      return line.slice(0, 220);
    }
  }

  return "";
}

export function isFollowupEnabled(session: ParsedSessionRecord | ParsedSessionMeta | null): boolean {
  if (!session || !getRuntimeConfig().enableFollowup) {
    return false;
  }

  const meta = "meta" in session ? session.meta : session;
  if ((meta.source ?? "").trim().toLowerCase() !== "codex") {
    return false;
  }

  return Boolean(meta.followup_supported || meta.resume_cmd?.trim());
}

export async function readRuntimeSession(sessionId: string): Promise<ParsedSessionRecord | null> {
  const trimmedId = sessionId.trim();
  if (!trimmedId) {
    return null;
  }

  const db = openRuntimeDatabase();
  if (!db) {
    return null;
  }

  try {
    const row = loadSessionRow(db, trimmedId);
    if (!row) {
      return null;
    }

    return normalizeSession(row, loadTurns(db, trimmedId));
  } finally {
    db.close();
  }
}

export async function readParsedSession(sessionId: string): Promise<ParsedSessionRecord | null> {
  return readRuntimeSession(sessionId);
}

export async function listRuntimeSessions(): Promise<RuntimeSessionListItem[]> {
  const db = openRuntimeDatabase();
  if (!db) {
    return [];
  }

  try {
    const rows = db
      .prepare(
        `
          SELECT
            id,
            source,
            title,
            summary,
            project,
            cwd,
            git_branch,
            model,
            start_ts,
            end_ts,
            turn_count,
            resume_cmd,
            input_tokens,
            output_tokens,
            cache_read_input_tokens,
            cache_creation_input_tokens,
            computer
          FROM session_list_items
          ORDER BY COALESCE(end_ts, start_ts) DESC, id DESC
        `,
      )
      .all() as SessionRow[];

    return rows.map((row) => ({
      id: row.id,
      source: row.source,
      title: row.title || row.id.slice(0, 8),
      summary: row.summary || "",
      project: row.project || "",
      cwd: row.cwd || "",
      model: row.model || "",
      date: row.start_ts || "",
      end_date: row.end_ts || row.start_ts || "",
      turn_count: row.turn_count || 0,
      usage: usageFromRow(row),
      resume_cmd: row.resume_cmd || "",
      followup_supported: Boolean(row.resume_cmd),
    }));
  } finally {
    db.close();
  }
}

export async function renderTurn(turn: ParsedSessionTurn): Promise<RenderedTurn | null> {
  const userMarkdown = getTurnUserMarkdown(turn);
  const assistantMarkdown = getTurnAssistantMarkdown(turn);

  const [userHtml, assistantHtml] = await Promise.all([
    renderMarkdown(userMarkdown),
    renderMarkdown(assistantMarkdown),
  ]);

  if (!userHtml && !assistantHtml) {
    return null;
  }

  return {
    index: turn.index,
    timestamp: turn.timestamp ?? "",
    userHtml,
    assistantHtml,
  };
}

export async function renderTurns(turns: ParsedSessionTurn[]): Promise<RenderedTurn[]> {
  const rendered = await Promise.all(turns.map((turn) => renderTurn(turn)));
  return rendered.filter((turn): turn is RenderedTurn => Boolean(turn));
}
