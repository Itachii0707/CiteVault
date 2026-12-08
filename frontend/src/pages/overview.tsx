import { Link, useNavigate } from "react-router";
import {
  ArrowUpRight,
  CheckCircle2,
  Database,
  FileText,
  FolderGit2,
  MessageSquare,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useConversations } from "@/hooks/use-conversations";
import { useDocuments } from "@/hooks/use-documents";
import { useRepositories } from "@/hooks/use-repositories";
import { useSettings } from "@/hooks/use-settings";
import { useSystemStatus, useWorkspaces } from "@/hooks/use-workspaces";

const QUICK_PROMPTS = [
  "Summarize the main architecture decisions with exact file or page citations",
  "Trace cross-file imports and entrypoints in the indexed codebase",
  "Compare local retrieval configuration and offline guardrails",
];

export default function OverviewPage() {
  const navigate = useNavigate();
  const { settings } = useSettings();
  const { data: workspaces } = useWorkspaces();
  const { data: documents, isLoading: docsLoading } = useDocuments();
  const { data: repositories, isLoading: reposLoading } = useRepositories();
  const { conversations } = useConversations();
  const { data: systemStatus, isLoading: statusLoading } = useSystemStatus();

  const activeWorkspace = workspaces?.find((w) => w.id === settings.workspaceId);
  const totalDocChunks = documents?.reduce((sum, d) => sum + d.chunks, 0) ?? 0;
  const totalRepoFiles = repositories?.reduce((sum, r) => sum + r.files_count, 0) ?? 0;
  const totalRepoChunks = repositories?.reduce((sum, r) => sum + r.chunks_count, 0) ?? 0;

  return (
    <div className="h-full overflow-auto bg-background p-6">
      <div className="mx-auto flex max-w-5xl flex-col gap-8">
        {/* Clean workspace header */}
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-border pb-6">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-2xl font-semibold tracking-tight text-foreground text-balance">
                Overview
              </h1>
              <Badge variant="outline" className="font-mono text-[11px]">
                {activeWorkspace?.name ?? settings.workspaceId}
              </Badge>
            </div>
            <p className="mt-1 text-sm text-muted-foreground text-pretty">
              Local-first document &amp; repository intelligence powered by Ollama and hybrid retrieval.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link to="/chat">
              <Button size="sm">
                <MessageSquare className="mr-1.5 size-3.5" />
                Ask Assistant
              </Button>
            </Link>
            <Link to="/upload">
              <Button variant="outline" size="sm">
                <Upload className="mr-1.5 size-3.5" />
                Upload Docs
              </Button>
            </Link>
            <Link to="/repositories">
              <Button variant="outline" size="sm">
                <FolderGit2 className="mr-1.5 size-3.5" />
                Codebases
              </Button>
            </Link>
          </div>
        </div>

        {/* Hairline 4-metric strip (zero heavy card grids) */}
        <section className="grid grid-cols-1 divide-y divide-border overflow-hidden rounded-lg border border-border bg-card sm:grid-cols-2 sm:divide-x lg:grid-cols-4 lg:divide-y-0">
          {[
            {
              label: "Documents",
              value: docsLoading ? null : (documents?.length ?? 0),
              sub: `${totalDocChunks} chunks indexed`,
            },
            {
              label: "Codebases",
              value: reposLoading ? null : (repositories?.length ?? 0),
              sub: `${totalRepoFiles} files · ${totalRepoChunks} AST chunks`,
            },
            {
              label: "Total Vectors",
              value: docsLoading || reposLoading ? null : totalDocChunks + totalRepoChunks,
              sub: "Hybrid BM25 + ChromaDB",
            },
            {
              label: "Conversations",
              value: conversations.length,
              sub: `Model: ${settings.model}`,
            },
          ].map((stat) => (
            <div key={stat.label} className="flex flex-col gap-1 px-5 py-4">
              <span className="text-xs font-medium text-muted-foreground">{stat.label}</span>
              <span className="text-2xl font-semibold tracking-tight text-foreground tabular-nums">
                {stat.value === null ? <Skeleton className="h-7 w-14" /> : stat.value}
              </span>
              <span className="truncate text-xs text-muted-foreground tabular-nums">
                {stat.sub}
              </span>
            </div>
          ))}
        </section>

        {/* Suggested prompts bar */}
        <section className="flex flex-col gap-3">
          <div className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
            <Sparkles className="size-3.5 text-primary" />
            <span>Quick-start cited queries</span>
          </div>
          <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
            {QUICK_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => navigate(`/chat?q=${encodeURIComponent(prompt)}`)}
                className="group flex items-start justify-between gap-2 rounded-lg border border-border bg-card px-3.5 py-2.5 text-left text-xs text-foreground transition-colors hover:border-primary/50 hover:bg-muted/60"
              >
                <span className="leading-relaxed">{prompt}</span>
                <ArrowUpRight className="mt-0.5 size-3.5 shrink-0 text-muted-foreground transition-colors group-hover:text-primary" />
              </button>
            ))}
          </div>
        </section>

        {/* Local AI & Offline Diagnostics strip */}
        <section className="rounded-lg border border-border bg-card">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-5 py-3.5">
            <div className="flex items-center gap-2">
              {systemStatus?.ollama_reachable ? (
                <ShieldCheck className="size-4 text-emerald-600 dark:text-emerald-400" />
              ) : (
                <ShieldAlert className="size-4 text-amber-600 dark:text-amber-400" />
              )}
              <h2 className="text-sm font-semibold text-foreground">
                Local AI &amp; Offline Diagnostics
              </h2>
            </div>
            {systemStatus && (
              <div className="flex items-center gap-2">
                <Badge variant="outline" className="text-[11px]">
                  {systemStatus.offline_mode ? "Offline Enforced" : "Hybrid Policy"}
                </Badge>
                <Badge variant={systemStatus.ollama_reachable ? "default" : "destructive"} className="text-[11px]">
                  {systemStatus.ollama_reachable ? "Ollama Ready" : "Ollama Unreachable"}
                </Badge>
              </div>
            )}
          </div>

          {statusLoading || !systemStatus ? (
            <div className="p-5">
              <Skeleton className="h-14 w-full" />
            </div>
          ) : (
            <div className="flex flex-col divide-y divide-border">
              <div className="grid grid-cols-1 divide-y divide-border text-xs sm:grid-cols-2 sm:divide-x lg:grid-cols-4 lg:divide-y-0">
                <div className="px-5 py-3">
                  <div className="text-muted-foreground">Ollama Endpoint</div>
                  <div className="mt-1 truncate font-mono text-foreground">{systemStatus.ollama_base_url}</div>
                </div>
                <div className="px-5 py-3">
                  <div className="text-muted-foreground">Installed Models</div>
                  <div className="mt-1 truncate font-mono text-foreground">
                    {systemStatus.installed_models.length > 0
                      ? systemStatus.installed_models.join(", ")
                      : "None pulled"}
                  </div>
                </div>
                <div className="px-5 py-3">
                  <div className="text-muted-foreground">Retriever Strategy</div>
                  <div className="mt-1 font-mono text-foreground">{systemStatus.retriever_strategy}</div>
                </div>
                <div className="px-5 py-3">
                  <div className="text-muted-foreground">Embeddings</div>
                  <div className="mt-1 truncate font-mono text-foreground">{systemStatus.embedding_model}</div>
                </div>
              </div>

              {systemStatus.setup_instructions.length > 0 ? (
                <div className="bg-amber-500/5 px-5 py-3 text-xs text-foreground">
                  <span className="font-medium">Action needed: </span>
                  <span className="text-muted-foreground">
                    {systemStatus.setup_instructions.join(" · ")}
                  </span>
                </div>
              ) : (
                <div className="flex items-center gap-2 px-5 py-2.5 text-xs text-muted-foreground">
                  <CheckCircle2 className="size-3.5 text-emerald-600 dark:text-emerald-400" />
                  Local model inference and air-gapped policy checks passed.
                </div>
              )}
            </div>
          )}
        </section>

        {/* Hairline Workspace Assets & Recent Chats */}
        <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="overflow-hidden rounded-lg border border-border bg-card">
            <div className="flex items-center justify-between border-b border-border px-4 py-3">
              <h2 className="text-sm font-semibold text-foreground">Indexed Knowledge</h2>
              <div className="flex items-center gap-3 text-xs">
                <Link to="/documents" className="text-primary hover:underline">
                  Documents
                </Link>
                <Link to="/repositories" className="text-primary hover:underline">
                  Repositories
                </Link>
              </div>
            </div>
            <div className="divide-y divide-border">
              {documents?.slice(0, 3).map((doc) => (
                <div
                  key={doc.doc_id}
                  className="flex items-center justify-between px-4 py-2.5 text-xs"
                >
                  <span className="flex items-center gap-2 min-w-0 text-foreground">
                    <FileText className="size-3.5 shrink-0 text-muted-foreground" />
                    <span className="truncate font-medium">{doc.filename}</span>
                  </span>
                  <span className="shrink-0 font-mono text-muted-foreground tabular-nums">
                    {doc.chunks} chunks
                  </span>
                </div>
              ))}
              {repositories?.slice(0, 3).map((repo) => (
                <Link
                  key={repo.id}
                  to={`/repositories?repo=${encodeURIComponent(repo.id)}`}
                  className="flex items-center justify-between px-4 py-2.5 text-xs transition-colors hover:bg-muted/60"
                >
                  <span className="flex items-center gap-2 min-w-0 text-foreground">
                    <Database className="size-3.5 shrink-0 text-primary" />
                    <span className="truncate font-medium">{repo.name}</span>
                  </span>
                  <span className="shrink-0 font-mono text-muted-foreground tabular-nums">
                    {repo.files_count} files
                  </span>
                </Link>
              ))}
              {(!documents || documents.length === 0) &&
                (!repositories || repositories.length === 0) && (
                  <p className="px-4 py-6 text-center text-xs text-muted-foreground">
                    No documents or repositories indexed in this workspace yet.
                  </p>
                )}
            </div>
          </div>

          <div className="overflow-hidden rounded-lg border border-border bg-card">
            <div className="flex items-center justify-between border-b border-border px-4 py-3">
              <h2 className="text-sm font-semibold text-foreground">Recent Conversations</h2>
              <Link to="/chat" className="text-xs text-primary hover:underline">
                New Chat
              </Link>
            </div>
            <div className="divide-y divide-border">
              {conversations.length > 0 ? (
                conversations.slice(0, 6).map((conv) => (
                  <Link
                    key={conv.id}
                    to={`/chat/${conv.id}`}
                    className="flex items-center justify-between px-4 py-2.5 text-xs transition-colors hover:bg-muted/60"
                  >
                    <span className="truncate font-medium text-foreground">{conv.title}</span>
                    <span className="shrink-0 text-muted-foreground">Resume</span>
                  </Link>
                ))
              ) : (
                <p className="px-4 py-6 text-center text-xs text-muted-foreground">
                  No saved chats yet. Ask a question to create a verifiable thread.
                </p>
              )}
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
