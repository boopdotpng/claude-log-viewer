export interface SessionIndex {
  sessions: SessionMeta[];
  generated_at: string;
}

export interface SessionMeta {
  id: string;
  slug: string | null;
  project: string;
  cwd: string;
  git_branch: string;
  model: string;
  start_ts: string;
  end_ts: string;
  turn_count: number;
  resume_cmd: string;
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
}

export type Route =
  | { page: "home" }
  | { page: "session"; id: string }
  | { page: "search"; query: string };
