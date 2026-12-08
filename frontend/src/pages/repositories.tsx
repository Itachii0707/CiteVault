import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import {
  ArrowRight,
  Code2,
  FolderGit2,
  FolderOpen,
  GitBranch,
  Link2,
  Loader2,
  Plus,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { PrismLight as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark, oneLight } from "react-syntax-highlighter/dist/esm/styles/prism";
import python from "react-syntax-highlighter/dist/esm/languages/prism/python";
import javascript from "react-syntax-highlighter/dist/esm/languages/prism/javascript";
import typescript from "react-syntax-highlighter/dist/esm/languages/prism/typescript";
import tsx from "react-syntax-highlighter/dist/esm/languages/prism/tsx";
import jsx from "react-syntax-highlighter/dist/esm/languages/prism/jsx";
import java from "react-syntax-highlighter/dist/esm/languages/prism/java";
import cpp from "react-syntax-highlighter/dist/esm/languages/prism/cpp";
import c from "react-syntax-highlighter/dist/esm/languages/prism/c";
import json from "react-syntax-highlighter/dist/esm/languages/prism/json";
import yaml from "react-syntax-highlighter/dist/esm/languages/prism/yaml";
import markdown from "react-syntax-highlighter/dist/esm/languages/prism/markdown";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  useDeleteRepository,
  useIngestRepository,
  useRefreshRepository,
  useRepositories,
  useRepositoryDependencies,
  useRepositoryFileContent,
  useRepositoryFiles,
} from "@/hooks/use-repositories";
import { useSettings } from "@/hooks/use-settings";
import { cn } from "@/lib/utils";

SyntaxHighlighter.registerLanguage("python", python);
SyntaxHighlighter.registerLanguage("javascript", javascript);
SyntaxHighlighter.registerLanguage("typescript", typescript);
SyntaxHighlighter.registerLanguage("tsx", tsx);
SyntaxHighlighter.registerLanguage("jsx", jsx);
SyntaxHighlighter.registerLanguage("java", java);
SyntaxHighlighter.registerLanguage("cpp", cpp);
SyntaxHighlighter.registerLanguage("c", c);
SyntaxHighlighter.registerLanguage("json", json);
SyntaxHighlighter.registerLanguage("yaml", yaml);
SyntaxHighlighter.registerLanguage("markdown", markdown);

export default function RepositoriesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { settings } = useSettings();
  const isDark = settings.theme === "dark";

  const { data: repositories, isLoading } = useRepositories();
  const ingestMutation = useIngestRepository();
  const refreshMutation = useRefreshRepository();
  const deleteMutation = useDeleteRepository();

  const [addOpen, setAddOpen] = useState(false);
  const [sourceType, setSourceType] = useState<"github" | "local">("local");
  const [sourceInput, setSourceInput] = useState("");
  const [fileFilter, setFileFilter] = useState("");

  const repoParam = searchParams.get("repo");
  const pathParam = searchParams.get("path");
  const highlightStart = Number(searchParams.get("start") || 0);
  const highlightEnd = Number(searchParams.get("end") || 0);

  const activeRepoId = useMemo(() => {
    if (repoParam && repositories?.some((r) => r.id === repoParam)) {
      return repoParam;
    }
    return repositories?.[0]?.id ?? null;
  }, [repositories, repoParam]);

  const { data: filesData, isLoading: filesLoading } = useRepositoryFiles(activeRepoId);
  const filteredFiles = useMemo(() => {
    const list = filesData?.files ?? [];
    if (!fileFilter.trim()) return list;
    const q = fileFilter.trim().toLowerCase();
    return list.filter((f) => f.file_path.toLowerCase().includes(q));
  }, [filesData, fileFilter]);

  const activeFilePath = useMemo(() => {
    if (pathParam && filesData?.files.some((f) => f.file_path === pathParam)) {
      return pathParam;
    }
    return filesData?.files[0]?.file_path ?? null;
  }, [filesData, pathParam]);

  const { data: fileContent, isLoading: contentLoading } = useRepositoryFileContent(
    activeRepoId,
    activeFilePath
  );
  const { data: depsData } = useRepositoryDependencies(activeRepoId, activeFilePath);

  const fileDependencies = fileContent?.dependencies ?? depsData?.dependencies ?? [];

  async function handleIngest(e: React.FormEvent) {
    e.preventDefault();
    if (!sourceInput.trim()) return;
    try {
      const repo = await ingestMutation.mutateAsync({
        source_type: sourceType,
        source: sourceInput.trim(),
      });
      setSourceInput("");
      setAddOpen(false);
      setSearchParams({ repo: repo.id });
      toast.success(
        `Indexed ${repo.name} (${repo.files_count} files, ${repo.chunks_count} chunks)`
      );
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Repository indexing failed");
    }
  }

  async function handleRefresh(repoId: string) {
    try {
      const res = await refreshMutation.mutateAsync(repoId);
      toast.success(
        `Refreshed ${res.name}: ${res.files_indexed ?? 0} updated, ${res.files_skipped ?? 0} unchanged`
      );
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Refresh failed");
    }
  }

  async function handleDelete(repoId: string, name: string) {
    try {
      await deleteMutation.mutateAsync(repoId);
      if (activeRepoId === repoId) {
        setSearchParams({});
      }
      toast.success(`Removed ${name} from workspace index`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Delete failed");
    }
  }

  function jumpToLines(start: number, end: number) {
    if (!activeRepoId || !activeFilePath) return;
    setSearchParams({
      repo: activeRepoId,
      path: activeFilePath,
      start: String(start),
      end: String(end),
    });
  }

  return (
    <div className="flex h-full flex-col gap-4 overflow-hidden bg-background p-6">
      {/* Compact Header with modal CTA */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-border pb-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground text-balance">
            Codebases &amp; Explorer
          </h1>
          <p className="mt-0.5 text-xs text-muted-foreground text-pretty">
            Inspect indexed source trees, AST symbols, and cross-file imports locally.
          </p>
        </div>
        <Button
          size="sm"
          onClick={() => {
            setSourceInput("");
            setAddOpen(true);
          }}
        >
          <Plus className="mr-1.5 size-3.5" />
          Add Repository
        </Button>
      </div>

      {/* Full-height 3-pane Code Explorer */}
      <div className="grid flex-1 min-h-0 grid-cols-1 gap-4 lg:grid-cols-[270px_1fr_270px]">
        {/* Left: Repos & File Tree */}
        <section className="flex min-h-0 flex-col overflow-hidden rounded-lg border border-border bg-card">
          <div className="flex items-center justify-between border-b border-border px-3 py-2.5 text-xs font-semibold text-foreground">
            <span>Repositories ({repositories?.length ?? 0})</span>
          </div>

          {isLoading ? (
            <div className="p-4 text-xs text-muted-foreground">Loading repositories...</div>
          ) : !repositories || repositories.length === 0 ? (
            <div className="flex flex-1 flex-col items-center justify-center gap-2 p-6 text-center text-muted-foreground">
              <Code2 className="size-8 opacity-40" />
              <p className="text-xs">No repositories indexed yet.</p>
              <Button variant="outline" size="xs" onClick={() => setAddOpen(true)}>
                Add Repository
              </Button>
            </div>
          ) : (
            <div className="divide-y divide-border max-h-40 overflow-y-auto border-b border-border">
              {repositories.map((repo) => {
                const isSelected = repo.id === activeRepoId;
                return (
                  <div
                    key={repo.id}
                    onClick={() => setSearchParams({ repo: repo.id })}
                    className={cn(
                      "cursor-pointer px-3 py-2 text-xs transition-colors",
                      isSelected ? "bg-primary/10" : "hover:bg-muted/60"
                    )}
                  >
                    <div className="flex items-center justify-between gap-1.5">
                      <span
                        className={cn(
                          "truncate font-medium",
                          isSelected ? "text-primary" : "text-foreground"
                        )}
                      >
                        {repo.name}
                      </span>
                      <div className="flex items-center gap-0.5 shrink-0">
                        <button
                          type="button"
                          aria-label={`Refresh ${repo.name}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            handleRefresh(repo.id);
                          }}
                          className="rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
                        >
                          <RefreshCw
                            className={cn(
                              "size-3",
                              refreshMutation.isPending && "animate-spin"
                            )}
                          />
                        </button>
                        <button
                          type="button"
                          aria-label={`Delete ${repo.name}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDelete(repo.id, repo.name);
                          }}
                          className="rounded p-1 text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                        >
                          <Trash2 className="size-3" />
                        </button>
                      </div>
                    </div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground tabular-nums">
                      <span>{repo.source_type}</span>
                      {repo.branch && (
                        <span className="inline-flex items-center gap-0.5 font-mono">
                          <GitBranch className="size-3" />
                          {repo.branch}
                        </span>
                      )}
                      <span>{repo.files_count} files</span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {activeRepoId && (
            <div className="flex flex-1 min-h-0 flex-col">
              <div className="border-b border-border p-2">
                <Input
                  value={fileFilter}
                  onChange={(e) => setFileFilter(e.target.value)}
                  placeholder="Filter files..."
                  className="h-7 text-xs font-mono"
                />
              </div>
              <ScrollArea className="flex-1 min-h-0">
                <div className="flex flex-col gap-0.5 p-2">
                  {filesLoading ? (
                    <p className="p-2 text-xs text-muted-foreground">Loading files...</p>
                  ) : (
                    filteredFiles.map((f) => (
                      <button
                        key={f.file_path}
                        type="button"
                        onClick={() => {
                          setSearchParams({
                            repo: activeRepoId,
                            path: f.file_path,
                          });
                        }}
                        className={cn(
                          "flex items-center justify-between rounded px-2 py-1 text-left font-mono text-xs transition-colors",
                          activeFilePath === f.file_path
                            ? "bg-primary/15 text-primary font-medium"
                            : "text-muted-foreground hover:bg-muted hover:text-foreground"
                        )}
                      >
                        <span className="truncate">{f.file_path}</span>
                        <span className="ml-2 text-[10px] opacity-75 shrink-0">
                          {f.language}
                        </span>
                      </button>
                    ))
                  )}
                </div>
              </ScrollArea>
            </div>
          )}
        </section>

        {/* Center: Syntax-Highlighted Code Viewer */}
        <section className="flex min-h-0 flex-col overflow-hidden rounded-lg border border-border bg-card">
          <div className="flex items-center justify-between border-b border-border px-4 py-2.5 text-xs">
            <div className="flex items-center gap-2 min-w-0">
              <Code2 className="size-4 text-muted-foreground shrink-0" />
              <span className="font-mono font-medium truncate text-foreground">
                {fileContent?.file_path ?? "Select a file to inspect"}
              </span>
              {highlightStart > 0 && (
                <Badge variant="default" className="font-mono text-[10px] tabular-nums">
                  L{highlightStart}
                  {highlightEnd > highlightStart ? `-L${highlightEnd}` : ""}
                </Badge>
              )}
            </div>
            {fileContent && (
              <span className="text-[11px] text-muted-foreground font-mono tabular-nums">
                {fileContent.symbols.length} symbols · {fileDependencies.length} imports
              </span>
            )}
          </div>
          <div className="flex-1 min-h-0 overflow-auto">
            {contentLoading ? (
              <div className="p-6 text-xs text-muted-foreground">Loading source file...</div>
            ) : fileContent ? (
              <SyntaxHighlighter
                language={fileContent.language}
                style={isDark ? oneDark : oneLight}
                showLineNumbers
                wrapLines
                lineProps={(lineNumber: number) => {
                  const highlighted =
                    highlightStart > 0 &&
                    lineNumber >= highlightStart &&
                    lineNumber <= (highlightEnd || highlightStart);
                  return {
                    style: highlighted
                      ? {
                          display: "block",
                          backgroundColor: "rgba(59, 130, 246, 0.16)",
                          boxShadow: "inset 0 0 0 1px rgba(59, 130, 246, 0.45)",
                          borderRadius: "4px",
                        }
                      : { display: "block" },
                  };
                }}
                customStyle={{
                  margin: 0,
                  padding: "1rem",
                  background: "transparent",
                  fontSize: "12px",
                  lineHeight: "1.6",
                  minWidth: "max-content",
                }}
              >
                {fileContent.content}
              </SyntaxHighlighter>
            ) : (
              <div className="flex h-full items-center justify-center p-8 text-xs text-muted-foreground">
                Select an indexed repository and source file to inspect AST symbols and cited lines.
              </div>
            )}
          </div>
        </section>

        {/* Right: AST Symbols & Cross-File Dependencies */}
        <section className="flex min-h-0 flex-col overflow-hidden rounded-lg border border-border bg-card">
          <div className="border-b border-border px-3 py-2.5 text-xs font-semibold text-foreground">
            Symbols &amp; Imports
          </div>
          <ScrollArea className="flex-1 min-h-0">
            <div className="flex flex-col divide-y divide-border">
              {/* AST Symbols */}
              <div className="p-3">
                <div className="mb-2 flex items-center justify-between text-[11px] font-medium text-muted-foreground">
                  <span>AST Symbols</span>
                  <span className="font-mono tabular-nums">{fileContent?.symbols.length ?? 0}</span>
                </div>
                {fileContent && fileContent.symbols.length > 0 ? (
                  <div className="flex flex-col gap-1">
                    {fileContent.symbols.map((sym, idx) => (
                      <button
                        key={`${sym.symbol_name}-${sym.start_line}-${idx}`}
                        type="button"
                        onClick={() => jumpToLines(sym.start_line, sym.end_line)}
                        className="flex items-center justify-between rounded px-2 py-1 text-left text-xs transition-colors hover:bg-muted"
                      >
                        <span className="truncate font-mono text-foreground">
                          {sym.symbol_name}
                        </span>
                        <span className="ml-2 shrink-0 font-mono text-[10px] text-muted-foreground tabular-nums">
                          {sym.symbol_type} · L{sym.start_line}
                        </span>
                      </button>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">No symbols for this file.</p>
                )}
              </div>

              {/* Outgoing Cross-File Imports */}
              <div className="p-3">
                <div className="mb-2 flex items-center justify-between text-[11px] font-medium text-muted-foreground">
                  <span className="inline-flex items-center gap-1">
                    <Link2 className="size-3" />
                    Outgoing Imports
                  </span>
                  <span className="font-mono tabular-nums">{fileDependencies.length}</span>
                </div>
                {fileDependencies.length > 0 ? (
                  <div className="flex flex-col gap-1.5">
                    {fileDependencies.map((dep, idx) =>
                      dep.resolved_file && activeRepoId ? (
                        <button
                          key={`${dep.target_module}-${idx}`}
                          type="button"
                          onClick={() =>
                            setSearchParams({
                              repo: activeRepoId,
                              path: dep.resolved_file!,
                            })
                          }
                          className="flex items-center justify-between gap-2 rounded border border-border bg-muted/40 px-2 py-1.5 text-left text-xs transition-colors hover:border-primary/50 hover:bg-primary/10"
                        >
                          <div className="min-w-0">
                            <div className="truncate font-mono text-primary">
                              {dep.resolved_file}
                            </div>
                            <div className="truncate font-mono text-[10px] text-muted-foreground">
                              from {dep.target_module}
                            </div>
                          </div>
                          <ArrowRight className="size-3 shrink-0 text-primary" />
                        </button>
                      ) : (
                        <div
                          key={`${dep.target_module}-${idx}`}
                          className="flex items-center justify-between rounded px-2 py-1 font-mono text-xs text-muted-foreground"
                        >
                          <span className="truncate">{dep.target_module}</span>
                          <span className="text-[10px]">ext</span>
                        </div>
                      )
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">No imports detected in this file.</p>
                )}
              </div>
            </div>
          </ScrollArea>
        </section>
      </div>

      {/* Add Source Repository Modal Dialog */}
      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent>
          <form onSubmit={handleIngest}>
            <DialogHeader>
              <DialogTitle>Add Source Repository</DialogTitle>
              <DialogDescription>
                Index a local directory (read-only) or clone a public GitHub repository. Secrets,
                node_modules, .venv, and build artifacts are excluded automatically.
              </DialogDescription>
            </DialogHeader>
            <div className="flex flex-col gap-3 py-4">
              <div className="flex rounded-md border border-border bg-muted p-0.5 self-start">
                <button
                  type="button"
                  onClick={() => setSourceType("local")}
                  className={cn(
                    "flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition-colors",
                    sourceType === "local"
                      ? "bg-background text-foreground shadow-xs"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  <FolderOpen className="size-3.5" />
                  Local Folder
                </button>
                <button
                  type="button"
                  onClick={() => setSourceType("github")}
                  className={cn(
                    "flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition-colors",
                    sourceType === "github"
                      ? "bg-background text-foreground shadow-xs"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  <FolderGit2 className="size-3.5" />
                  GitHub HTTPS
                </button>
              </div>
              <Input
                autoFocus
                value={sourceInput}
                onChange={(e) => setSourceInput(e.target.value)}
                placeholder={
                  sourceType === "github"
                    ? "https://github.com/owner/repository"
                    : "D:\\path\\to\\local\\repository"
                }
                className="font-mono text-xs"
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setAddOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={ingestMutation.isPending || !sourceInput.trim()}>
                {ingestMutation.isPending && <Loader2 className="mr-1.5 size-3.5 animate-spin" />}
                Index Codebase
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
