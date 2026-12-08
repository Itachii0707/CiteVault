import { useState } from "react";
import {
  ChevronDown,
  Cpu,
  Layers,
  Moon,
  Plus,
  ShieldCheck,
  Sun,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import {
  useAvailableModels,
  useCreateWorkspace,
  useSystemStatus,
  useWorkspaces,
} from "@/hooks/use-workspaces";
import { MODEL_OPTIONS, useSettings } from "@/hooks/use-settings";
import { cn } from "@/lib/utils";

const TOP_K_OPTIONS = [3, 5, 8, 12, 16];

export function TopWorkspaceBar() {
  const { settings, update: updateSettings } = useSettings();
  const { data: workspaces } = useWorkspaces();
  const createWorkspace = useCreateWorkspace();
  const { data: systemStatus } = useSystemStatus();
  const { data: modelsData } = useAvailableModels();

  const [newWorkspaceOpen, setNewWorkspaceOpen] = useState(false);
  const [workspaceName, setWorkspaceName] = useState("");

  const activeWorkspace =
    workspaces?.find((w) => w.id === settings.workspaceId)?.name ??
    settings.workspaceId;

  const modelOptions = modelsData?.models?.length ? modelsData.models : MODEL_OPTIONS;
  const modelLabel =
    modelOptions.find((m) => m.value === settings.model)?.label ?? settings.model;

  async function submitNewWorkspace(e: React.FormEvent) {
    e.preventDefault();
    if (!workspaceName.trim()) return;
    try {
      const ws = await createWorkspace.mutateAsync({ name: workspaceName.trim() });
      updateSettings({ workspaceId: ws.id });
      toast.success(`Switched to workspace "${ws.name}"`);
      setNewWorkspaceOpen(false);
      setWorkspaceName("");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to create workspace");
    }
  }

  return (
    <header className="flex h-12 shrink-0 items-center justify-between gap-2 overflow-hidden border-b border-border bg-background/95 px-2.5 sm:px-4">
      {/* Left: Workspace Context */}
      <div className="flex items-center gap-2 min-w-0">
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <Button
                variant="outline"
                size="sm"
                className="h-7 max-w-[128px] sm:max-w-[180px] gap-1.5 border-border bg-card px-2 text-xs font-medium text-foreground"
              />
            }
          >
            <Layers className="size-3.5 shrink-0 text-primary" />
            <span className="truncate">{activeWorkspace}</span>
            <ChevronDown className="size-3 shrink-0 text-muted-foreground" />
          </DropdownMenuTrigger>
          <DropdownMenuContent className="min-w-[14rem]">
            <DropdownMenuRadioGroup
              value={settings.workspaceId}
              onValueChange={(value) => updateSettings({ workspaceId: value as string })}
            >
              {(workspaces ?? [{ id: "default", name: "Default Workspace" }]).map((ws) => (
                <DropdownMenuRadioItem key={ws.id} value={ws.id}>
                  {ws.name}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </DropdownMenuContent>
        </DropdownMenu>

        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => {
            setWorkspaceName("");
            setNewWorkspaceOpen(true);
          }}
          className="hidden h-7 gap-1 px-2 text-xs text-muted-foreground hover:text-foreground sm:inline-flex"
        >
          <Plus className="size-3" />
          Workspace
        </Button>
      </div>

      {/* Right: Model, Top-K, Local Runtime Pill & Theme Switcher */}
      <div className="flex items-center gap-1.5 min-w-0 shrink-0">
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <Button
                variant="outline"
                size="sm"
                className="h-7 max-w-[124px] sm:max-w-[170px] gap-1.5 border-border bg-card px-2 text-xs text-foreground"
              />
            }
          >
            <Cpu className="size-3.5 shrink-0 text-muted-foreground" />
            <span className="truncate font-mono text-[11px]">{modelLabel}</span>
            <ChevronDown className="size-3 shrink-0 text-muted-foreground" />
          </DropdownMenuTrigger>
          <DropdownMenuContent className="min-w-[15rem]" align="end">
            <DropdownMenuRadioGroup
              value={settings.model}
              onValueChange={(value) => updateSettings({ model: value as string })}
            >
              {modelOptions.map((opt) => (
                <DropdownMenuRadioItem key={opt.value} value={opt.value}>
                  <span className="flex w-full items-baseline justify-between gap-3">
                    <span className="font-mono text-xs">{opt.label}</span>
                    {opt.hint && (
                      <span className="text-[10px] uppercase tracking-wider text-muted-foreground">
                        {opt.hint}
                      </span>
                    )}
                  </span>
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </DropdownMenuContent>
        </DropdownMenu>

        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <Button
                variant="outline"
                size="sm"
                className="hidden h-7 gap-1 border-border bg-card px-2 font-mono text-[11px] text-muted-foreground sm:inline-flex"
              />
            }
          >
            <span>Top-{settings.topK}</span>
            <ChevronDown className="size-3" />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="min-w-[8rem]">
            <DropdownMenuRadioGroup
              value={String(settings.topK)}
              onValueChange={(val) => updateSettings({ topK: Number(val) })}
            >
              {TOP_K_OPTIONS.map((k) => (
                <DropdownMenuRadioItem key={k} value={String(k)}>
                  Top-{k} chunks
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
          </DropdownMenuContent>
        </DropdownMenu>

        <div
          title={
            systemStatus?.ollama_reachable
              ? "Offline mode active — local Ollama reachable"
              : "Offline mode active — start local Ollama"
          }
          className="hidden items-center gap-1.5 rounded-md border border-border bg-card px-2 py-1 text-[11px] font-medium text-muted-foreground md:inline-flex"
        >
          <ShieldCheck
            className={cn(
              "size-3.5",
              systemStatus?.ollama_reachable
                ? "text-emerald-600 dark:text-emerald-400"
                : "text-amber-600 dark:text-amber-400"
            )}
          />
          <span>{systemStatus?.ollama_reachable ? "Local Ready" : "Offline"}</span>
        </div>

        <Button
          type="button"
          variant="ghost"
          size="icon"
          aria-label="Toggle color theme"
          title={settings.theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
          className="size-7 text-muted-foreground hover:text-foreground"
          onClick={() =>
            updateSettings({ theme: settings.theme === "dark" ? "light" : "dark" })
          }
        >
          {settings.theme === "dark" ? (
            <Sun className="size-3.5" />
          ) : (
            <Moon className="size-3.5" />
          )}
        </Button>
      </div>

      <Dialog open={newWorkspaceOpen} onOpenChange={setNewWorkspaceOpen}>
        <DialogContent>
          <form onSubmit={submitNewWorkspace}>
            <DialogHeader>
              <DialogTitle>Create Workspace</DialogTitle>
              <DialogDescription>
                Isolate documents, source repositories, and conversations in a separate workspace.
              </DialogDescription>
            </DialogHeader>
            <div className="py-4">
              <Input
                autoFocus
                placeholder="e.g., Backend Architecture"
                value={workspaceName}
                onChange={(e) => setWorkspaceName(e.target.value)}
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setNewWorkspaceOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={!workspaceName.trim() || createWorkspace.isPending}>
                Create
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </header>
  );
}
