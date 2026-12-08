import type {
  ConversationDetail,
  ConversationSummary,
  DocumentChunksResponse,
  DocumentInfo,
  EvaluationScore,
  IndexJobResponse,
  ModelOption,
  QueryRequest,
  QueryResponse,
  RepositoryDependencyEntry,
  RepositoryFileContent,
  RepositoryFileEntry,
  RepositoryInfo,
  RepositoryStatsResponse,
  SystemStatusResponse,
  UploadResponse,
  WorkspaceInfo,
} from "./types";

const BASE_URL = import.meta.env.VITE_API_URL ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: { ...init?.headers },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? `Request failed: ${res.status}`);
  }
  return res.json();
}

export const api = {
  health: () => request<{ status: string }>("/health"),

  systemStatus: () => request<SystemStatusResponse>("/api/system/status"),

  listModels: () =>
    request<{
      offline_mode: boolean;
      ollama_reachable: boolean;
      default_model: string;
      models: ModelOption[];
    }>("/api/models"),

  listWorkspaces: () => request<WorkspaceInfo[]>("/api/workspaces"),

  createWorkspace: (name: string, description = "") =>
    request<WorkspaceInfo>("/api/workspaces", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, description }),
    }),

  deleteWorkspace: (workspaceId: string) =>
    request<{ workspace_id: string; status: string }>(`/api/workspaces/${workspaceId}`, {
      method: "DELETE",
    }),

  listRepositories: (workspaceId?: string) =>
    request<RepositoryInfo[]>(
      workspaceId
        ? `/api/repositories?workspace_id=${encodeURIComponent(workspaceId)}`
        : "/api/repositories"
    ),

  ingestRepository: (body: {
    source_type: "github" | "local";
    source: string;
    workspace_id: string;
    name?: string;
  }) =>
    request<RepositoryInfo>("/api/repositories", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  refreshRepository: (repoId: string) =>
    request<RepositoryInfo>(`/api/repositories/${repoId}/refresh`, {
      method: "POST",
    }),

  listRepositoryFiles: (repoId: string) =>
    request<{ repo_id: string; file_count: number; files: RepositoryFileEntry[] }>(
      `/api/repositories/${repoId}/files`
    ),

  getRepositoryStats: (repoId: string) =>
    request<RepositoryStatsResponse>(`/api/repositories/${repoId}/stats`),

  getJobStatus: (jobId: string) =>
    request<IndexJobResponse>(`/api/jobs/${jobId}`),

  getRepositoryFile: (repoId: string, path: string) =>
    request<RepositoryFileContent>(
      `/api/repositories/${repoId}/file?path=${encodeURIComponent(path)}`
    ),

  getRepositoryDependencies: (repoId: string, filePath?: string) =>
    request<{
      repo_id: string;
      dependency_count: number;
      dependencies: RepositoryDependencyEntry[];
    }>(
      filePath
        ? `/api/repositories/${repoId}/dependencies?file_path=${encodeURIComponent(filePath)}`
        : `/api/repositories/${repoId}/dependencies`
    ),

  deleteRepository: (repoId: string) =>
    request<{ repo_id: string; chunks_deleted: number; status: string }>(
      `/api/repositories/${repoId}`,
      { method: "DELETE" }
    ),

  uploadFile: async (file: File, workspaceId = "default"): Promise<UploadResponse> => {
    const form = new FormData();
    form.append("file", file);
    return request<UploadResponse>(
      `/api/upload?workspace_id=${encodeURIComponent(workspaceId)}`,
      {
        method: "POST",
        body: form,
      }
    );
  },

  query: (body: QueryRequest) =>
    request<QueryResponse>("/api/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),

  listDocuments: (workspaceId?: string) =>
    request<DocumentInfo[]>(
      workspaceId
        ? `/api/documents?workspace_id=${encodeURIComponent(workspaceId)}`
        : "/api/documents"
    ),

  deleteDocument: (docId: string) =>
    request<{ doc_id: string; chunks_deleted: number; status: string }>(
      `/api/documents/${docId}`,
      { method: "DELETE" }
    ),

  getDocumentChunks: (docId: string, full = false) =>
    request<DocumentChunksResponse>(
      `/api/documents/${docId}/chunks${full ? "?full=true" : ""}`
    ),

  reindexDocument: (
    docId: string,
    body?: { chunk_size?: number; chunk_overlap?: number; strategy?: string }
  ) =>
    request<{ doc_id: string; filename: string; chunks_count: number; status: string }>(
      `/api/documents/${docId}/reindex`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body ?? {}),
      }
    ),

  listConversations: () =>
    request<ConversationSummary[]>("/api/conversations"),

  createConversation: (title = "New Chat") =>
    request<{ id: string; title: string; created_at: string }>("/api/conversations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    }),

  getConversation: (id: string) =>
    request<ConversationDetail>(`/api/conversations/${id}`),

  updateConversation: (id: string, patch: { title?: string; pinned?: boolean }) =>
    request<{ id: string; title: string; pinned: boolean }>(
      `/api/conversations/${id}`,
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(patch),
      }
    ),

  deleteConversation: (id: string) =>
    request<{ status: string }>(`/api/conversations/${id}`, { method: "DELETE" }),

  searchConversations: (q: string) =>
    request<ConversationSummary[]>(`/api/conversations/search?q=${encodeURIComponent(q)}`),

  // BUG FIX: previously returned r.text() unconditionally, so a 404 or 500
  //          would be silently downloaded as the "exported" body. Now we
  //          mirror `request()`'s error contract and throw on !ok, so the
  //          caller's catch branch shows the real error toast.
  exportConversation: async (id: string): Promise<string> => {
    const res = await fetch(`${BASE_URL}/api/conversations/${id}/export`);
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body.detail ?? `Export failed: ${res.status}`);
    }
    return res.text();
  },

  shareConversation: (id: string) =>
    request<{ share_token: string; share_url: string }>(
      `/api/conversations/${id}/share`,
      { method: "POST" }
    ),

  getShared: (token: string) =>
    request<ConversationDetail>(`/api/shared/${token}`),

  evaluateMessage: (messageId: string) =>
    request<EvaluationScore[]>(`/api/messages/${messageId}/evaluate`, {
      method: "POST",
    }),

  getEvaluation: (messageId: string) =>
    request<EvaluationScore[]>(`/api/messages/${messageId}/evaluation`),
};

export function wsUrl(): string {
  const base = BASE_URL || window.location.origin;
  const url = new URL("/api/chat", base);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}
