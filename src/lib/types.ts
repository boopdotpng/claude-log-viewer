export interface SessionIndex {
  sessions: SessionMeta[];
  generated_at: string;
}

export interface Usage {
  input_tokens: number;
  output_tokens: number;
  cache_read_input_tokens: number;
  cache_creation_input_tokens: number;
}

export interface SessionMeta {
  id: string;
  slug: string | null;
  source?: "claude" | "codex";
  title: string | null;
  project: string;
  cwd: string;
  git_branch: string;
  model: string;
  start_ts: string;
  end_ts: string;
  turn_count: number;
  resume_cmd: string;
  summary: string | null;
  computer: string | null;
  usage?: Usage;
}

export interface Session {
  meta: SessionMeta;
  turns: Turn[];
}

export interface Turn {
  index: number;
  timestamp: string;
  user_text: string | null;
  blocks: Block[];
}

export type Block =
  | ThinkingBlock
  | TextBlock
  | ToolUseBlock
  | SubagentBlock;

export interface ThinkingBlock {
  type: "thinking";
  content: string;
}

export interface TextBlock {
  type: "text";
  content: string;
}

export interface ToolUseBlock {
  type: "tool_use";
  name: string;
  summary: string;
}

export interface SubagentBlock {
  type: "subagent";
  description: string;
  agent_type: string;
  final_output: string | null;
}

export interface SearchChunk {
  id: string;
  session_id: string;
  turn_index: number;
  preview: string;
  session_slug: string | null;
  session_title: string | null;
}

export interface DeleteSessionResult {
  session_id: string;
  source: "claude" | "codex";
  computer: string | null;
  source_kind: "local" | "import";
  source_location: string;
  removed_source_paths: string[];
  removed_session_json: boolean;
  removed_index_entry: boolean;
  removed_search_chunks: number;
  embeddings_reset: boolean;
}

export type Route =
  | { page: "home" }
  | { page: "session"; id: string }
  | { page: "search"; query: string };
