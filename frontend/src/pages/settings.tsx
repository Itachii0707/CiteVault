import { Moon, RotateCcw, ShieldCheck, Sun } from "lucide-react";
import { toast } from "sonner";
import type { SourceMode } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Slider } from "@/components/ui/slider";
import { MODEL_OPTIONS, useSettings } from "@/hooks/use-settings";
import { useAvailableModels, useSystemStatus, useWorkspaces } from "@/hooks/use-workspaces";
import { cn } from "@/lib/utils";

const SCOPE_MODES: { value: SourceMode; label: string; description: string }[] = [
  { value: "all", label: "All Sources", description: "Search both documents and indexed code" },
  { value: "document", label: "Docs Only", description: "Restrict retrieval to PDF/DOCX/MD/TXT/HTML" },
  { value: "repository", label: "Code Only", description: "Restrict retrieval to indexed repositories" },
  { value: "auto", label: "Auto Router", description: "Classify question intent automatically" },
];

export default function SettingsPage() {
  const { settings, update } = useSettings();
  const { data: workspaces } = useWorkspaces();
  const { data: modelsData } = useAvailableModels();
  const { data: systemStatus } = useSystemStatus();

  const models = modelsData?.models?.length ? modelsData.models : MODEL_OPTIONS;

  function handleReset() {
    update({
      model: systemStatus?.default_model ?? "qwen2.5-coder:3b",
      topK: 5,
      sourceMode: "all",
      reducedMotion: false,
    });
    toast.success("Restored default settings");
  }

  return (
    <div className="h-full overflow-auto p-6">
      <div className="mx-auto flex max-w-4xl flex-col gap-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-balance">Settings</h1>
            <p className="text-sm text-muted-foreground text-pretty">
              Configure local model defaults, retrieval scope, appearance, and workspace diagnostics.
            </p>
          </div>
          <Button variant="outline" size="sm" onClick={handleReset}>
            <RotateCcw className="mr-1.5 size-3.5" />
            Reset Defaults
          </Button>
        </div>

        {/* Appearance & Accessibility */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Appearance & Motion</CardTitle>
            <CardDescription>
              Theme and accessibility preferences stored locally in your browser.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="text-sm font-medium">Color Theme</div>
                <p className="text-xs text-muted-foreground">
                  Switch between clean neutral light surfaces and dark graphite workspace mode.
                </p>
              </div>
              <div className="flex rounded-lg border border-border bg-muted p-1">
                <button
                  type="button"
                  onClick={() => update({ theme: "light" })}
                  className={cn(
                    "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
                    settings.theme === "light"
                      ? "bg-background text-foreground shadow-xs"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  <Sun className="size-3.5" />
                  Light
                </button>
                <button
                  type="button"
                  onClick={() => update({ theme: "dark" })}
                  className={cn(
                    "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
                    settings.theme === "dark"
                      ? "bg-background text-foreground shadow-xs"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  <Moon className="size-3.5" />
                  Dark
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 border-t border-border pt-4">
              <div>
                <div className="text-sm font-medium">Reduced Motion</div>
                <p className="text-xs text-muted-foreground">
                  Minimize interface transitions for keyboard-first workflows.
                </p>
              </div>
              <Button
                variant={settings.reducedMotion ? "default" : "outline"}
                size="sm"
                onClick={() => update({ reducedMotion: !settings.reducedMotion })}
              >
                {settings.reducedMotion ? "Enabled" : "Disabled"}
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Workspace & Retrieval Defaults */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Workspace & Retrieval Defaults</CardTitle>
            <CardDescription>
              Controls active workspace scope, local Ollama model, and chunk budget.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5">
            <div className="flex flex-col gap-2">
              <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                Active Workspace
              </span>
              <div className="flex flex-wrap gap-2">
                {(workspaces ?? [{ id: "default", name: "Default Workspace" }]).map((ws) => (
                  <Button
                    key={ws.id}
                    variant={settings.workspaceId === ws.id ? "default" : "outline"}
                    size="sm"
                    onClick={() => {
                      update({ workspaceId: ws.id });
                      toast.success(`Active workspace: ${ws.name}`);
                    }}
                  >
                    {ws.name}
                  </Button>
                ))}
              </div>
            </div>

            <div className="flex flex-col gap-2">
              <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                Local Ollama Model
              </span>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {models.map((m) => {
                  const selected = settings.model === m.value;
                  return (
                    <button
                      key={m.value}
                      type="button"
                      onClick={() => update({ model: m.value })}
                      className={cn(
                        "flex items-center justify-between rounded-lg border px-3 py-2.5 text-left text-xs transition-colors",
                        selected
                          ? "border-primary bg-primary/5 text-foreground"
                          : "border-border text-muted-foreground hover:border-foreground/30 hover:text-foreground"
                      )}
                    >
                      <span className="font-mono font-medium text-foreground">{m.label}</span>
                      <Badge variant={"installed" in m && m.installed ? "default" : "outline"}>
                        {"installed" in m ? (m.installed ? "Installed" : "Not Pulled") : m.hint}
                      </Badge>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                  Retrieved Chunks (Top-K)
                </span>
                <span className="text-sm font-mono tabular-nums">{settings.topK}</span>
              </div>
              <Slider
                min={1}
                max={20}
                value={[settings.topK]}
                onValueChange={(val) => {
                  const v = Array.isArray(val) ? val[0] : val;
                  update({ topK: v });
                }}
              />
            </div>

            <div className="flex flex-col gap-2">
              <span className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                Default Query Scope
              </span>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {SCOPE_MODES.map((mode) => (
                  <button
                    key={mode.value}
                    type="button"
                    onClick={() => update({ sourceMode: mode.value })}
                    className={cn(
                      "rounded-lg border px-3 py-2 text-left transition-colors",
                      settings.sourceMode === mode.value
                        ? "border-primary bg-primary/5"
                        : "border-border hover:border-foreground/30"
                    )}
                  >
                    <div className="text-xs font-medium text-foreground">{mode.label}</div>
                    <div className="text-[11px] text-muted-foreground">{mode.description}</div>
                  </button>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Backend Runtime Diagnostics */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <ShieldCheck className="size-4 text-primary" />
              <CardTitle className="text-base">Backend Runtime Configuration</CardTitle>
            </div>
            <CardDescription>
              Read-only server environment settings from the running FastAPI backend.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-3 text-xs sm:grid-cols-2">
            <div className="rounded-lg border border-border p-3">
              <div className="text-muted-foreground">Offline Mode</div>
              <div className="mt-1 font-mono">
                {systemStatus ? String(systemStatus.offline_mode) : "—"}
              </div>
            </div>
            <div className="rounded-lg border border-border p-3">
              <div className="text-muted-foreground">Strict Local Loopback</div>
              <div className="mt-1 font-mono">
                {systemStatus ? String(systemStatus.strict_local_llm) : "—"}
              </div>
            </div>
            <div className="rounded-lg border border-border p-3">
              <div className="text-muted-foreground">Embedding Provider / Model</div>
              <div className="mt-1 font-mono">
                {systemStatus
                  ? `${systemStatus.embedding_provider} (${systemStatus.embedding_model})`
                  : "—"}
              </div>
            </div>
            <div className="rounded-lg border border-border p-3">
              <div className="text-muted-foreground">Retriever Pipeline</div>
              <div className="mt-1 font-mono">{systemStatus?.retriever_strategy ?? "—"}</div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
