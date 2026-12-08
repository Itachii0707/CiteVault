export type SourceMode = "all" | "document" | "repository" | "auto";

export interface SourceInfo {
  doc_id: string;
  chunk_id: string;
  filename: string | null;
  score: number;
  excerpt: string;
  workspace_id?: string | null;
  source_kind?: string | null;
  page_number?: number | null;
  section?: string | null;
  file_path?: string | null;
  repo_id?: string | null;
  symbol_name?: string | null;
  start_line?: number | null;
  end_line?: number | null;
}

export interface QueryRequest {
  query: string;
  top_k?: number;
  model?: string;
  workspace_id?: string;
  source_mode?: SourceMode;
}

export interface QueryResponse {
  answer: string;
  sources: SourceInfo[];
  confidence: number;
  latency_ms: number;
}

export interface UploadResponse {
  document_id: string;
  filename: string;
  chunks_count: number;
  status: "success" | "error";
  message?: string;
}

export interface DocumentInfo {
  doc_id: string;
  filename: string;
  chunks: number;
  upload_date: string;
  file_type: string | null;
  file_size_bytes: number | null;
  workspace_id?: string;
}

export interface WorkspaceInfo {
  id: string;
  name: string;
  description: string;
  created_at: string;
}

export interface RepositoryInfo {
  id: string;
  workspace_id: string;
  name: string;
  source_type: "github" | "local";
  source_label: string;
  branch: string;
  commit_sha: string;
  status: string;
  files_count: number;
  chunks_count: number;
  last_indexed_at: string;
  created_at: string;
  files_indexed?: number | null;
  files_skipped?: number | null;
  files_deleted?: number | null;
}

export interface RepositoryFileEntry {
  file_path: string;
  language: string;
  chunks_count: number;
  content_hash: string;
  updated_at: string;
}

export interface CodeSymbolSpan {
  symbol_name: string;
  symbol_type: string;
  start_line: number;
  end_line: number;
  parser_kind: string;
}

export interface RepositoryDependencyEntry {
  source_file: string;
  target_module: string;
  resolved_file: string | null;
  language: string;
}

export interface RepositoryFileContent {
  repo_id: string;
  file_path: string;
  language: string;
  content: string;
  symbols: CodeSymbolSpan[];
  dependencies?: RepositoryDependencyEntry[];
}

export interface ModelOption {
  value: string;
  label: string;
  provider: string;
  installed: boolean;
  hint: string;
}

export interface SystemStatusResponse {
  app_name: string;
  offline_mode: boolean;
  strict_local_llm: boolean;
  default_model: string;
  ollama_base_url: string;
  ollama_reachable: boolean;
  installed_models: string[];
  ollama_error: string | null;
  recommended_models: string[];
  embedding_provider: string;
  embedding_model: string;
  retriever_strategy: string;
  embedding_cache_ready?: boolean;
  setup_instructions: string[];
}

export interface ChunkInfo {
  chunk_id: string;
  excerpt: string;
  content?: string;
  metadata: Record<string, unknown>;
}

export interface RepositoryStatsResponse {
  repo_id: string;
  files_count: number;
  chunks_count: number;
  symbols_count: number;
  dependencies_count?: number;
  resolved_dependencies_count?: number;
  languages: Record<string, number>;
  parsers: Record<string, number>;
}

export interface IndexJobResponse {
  id: string;
  workspace_id: string;
  target_id: string;
  job_type: string;
  status: string;
  detail: string;
  result?: RepositoryInfo;
  created_at: string;
  updated_at: string;
}

export interface DocumentChunksResponse {
  doc_id: string;
  filename: string;
  chunk_count: number;
  chunks: ChunkInfo[];
}

export interface WsTokenMessage {
  type: "token";
  content: string;
}

export interface WsReasoningMessage {
  type: "reasoning";
  content: string;
}

export interface WsStatusMessage {
  type: "status";
  content: string;
}

export interface WsDoneMessage {
  type: "done";
  sources: SourceInfo[];
  message_id: string | null;
  conversation_id: string | null;
}

export interface WsErrorMessage {
  type: "error";
  content: string;
}

/**
 * Per-request timing and token-cost summary emitted by the backend after
 * the "done" event. Mirrors the backend `StageTelemetry` dataclass.
 *
 * WHY a dedicated interface: keeps the telemetry shape self-documenting and
 * lets the UI consume it without casting or runtime duck-typing.
 */
export interface TelemetryPayload {
  retrieve_ms: number;
  generate_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  cost_usd: number;
}

export interface WsTelemetryMessage {
  type: "telemetry";
  content: TelemetryPayload;
}

export interface EvaluationScore {
  metric: string;
  score: number;
  reasoning: string;
  details?: string;
  judge_model?: string;
  evaluated_at?: string;
}

export interface WsEvaluationMessage {
  type: "evaluation";
  content: EvaluationScore;
}

export type WsMessage =
  | WsTokenMessage
  | WsReasoningMessage
  | WsStatusMessage
  | WsDoneMessage
  | WsErrorMessage
  | WsEvaluationMessage
  | WsTelemetryMessage;

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: SourceInfo[];
  /** LLM chain-of-thought tokens streamed before the answer. */
  reasoning?: string;
  /** Programmatic status events describing retrieval progress. */
  statusLog?: string[];
  /** Seconds spent on the CoT reasoning pass. Set when answer starts streaming. */
  thinkingSeconds?: number;
  /** True once the final `done` event has been received — used by the UI
   *  to decide when to collapse the Thinking panel. Kept open through the
   *  whole answer stream so reasoning stays visible in real time. */
  streamDone?: boolean;
  /** LLM-as-judge evaluation scores (faithfulness, relevancy, precision). */
  evaluation?: EvaluationScore[];
  /** Per-request timing and cost from the backend telemetry event. */
  telemetry?: TelemetryPayload;
}

export interface ConversationSummary {
  id: string;
  title: string;
  pinned: boolean;
  created_at: string;
  updated_at: string;
  share_token: string | null;
}

export interface MessageInfo {
  id: string;
  role: "user" | "assistant";
  content: string;
  model: string | null;
  created_at: string;
  sources: SourceInfo[];
}

export interface ConversationDetail extends ConversationSummary {
  messages: MessageInfo[];
}
