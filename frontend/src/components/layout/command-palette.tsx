import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router";
import {
  BarChart3,
  FileText,
  FolderGit2,
  FolderOpen,
  Layers,
  MessageSquare,
  Moon,
  Search,
  Settings,
  Sun,
  Upload,
} from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useConversations } from "@/hooks/use-conversations";
import { useDocuments } from "@/hooks/use-documents";
import { useRepositories } from "@/hooks/use-repositories";
import { useSettings } from "@/hooks/use-settings";
import { useWorkspaces } from "@/hooks/use-workspaces";
import { cn } from "@/lib/utils";

interface PaletteItem {
  id: string;
  group: string;
  label: string;
  hint?: string;
  icon: typeof Search;
  onSelect: () => void;
}

export const OPEN_PALETTE_EVENT = "citevault:open-palette";

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const navigate = useNavigate();
  const { settings, update: updateSettings } = useSettings();
  const { data: documents } = useDocuments();
  const { data: repositories } = useRepositories();
  const { data: workspaces } = useWorkspaces();
  const { conversations } = useConversations();

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((prev) => !prev);
      }
    }
    function onCustomOpen() {
      setOpen(true);
    }
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener(OPEN_PALETTE_EVENT, onCustomOpen);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener(OPEN_PALETTE_EVENT, onCustomOpen);
    };
  }, []);

  const items = useMemo<PaletteItem[]>(() => {
    const closeAnd = (fn: () => void) => () => {
      setOpen(false);
      setQuery("");
      fn();
    };

    const navItems: PaletteItem[] = [
      { id: "nav-overview", group: "Navigation", label: "Overview Dashboard", hint: "/overview", icon: Layers, onSelect: closeAnd(() => navigate("/overview")) },
      { id: "nav-welcome", group: "Navigation", label: "Product Showcase", hint: "/welcome", icon: Layers, onSelect: closeAnd(() => navigate("/welcome")) },
      { id: "nav-chat", group: "Navigation", label: "AI Chat Workspace", hint: "/chat", icon: MessageSquare, onSelect: closeAnd(() => navigate("/chat")) },
      { id: "nav-upload", group: "Navigation", label: "Upload Documents", hint: "/upload", icon: Upload, onSelect: closeAnd(() => navigate("/upload")) },
      { id: "nav-docs", group: "Navigation", label: "Document Library", hint: "/documents", icon: FolderOpen, onSelect: closeAnd(() => navigate("/documents")) },
      { id: "nav-repos", group: "Navigation", label: "Codebases & Explorer", hint: "/repositories", icon: FolderGit2, onSelect: closeAnd(() => navigate("/repositories")) },
      { id: "nav-eval", group: "Navigation", label: "Evaluation", hint: "/eval", icon: BarChart3, onSelect: closeAnd(() => navigate("/eval")) },
      { id: "nav-settings", group: "Navigation", label: "Settings & Diagnostics", hint: "/settings", icon: Settings, onSelect: closeAnd(() => navigate("/settings")) },
    ];

    const themeItem: PaletteItem = {
      id: "action-theme",
      group: "Preferences",
      label: settings.theme === "dark" ? "Switch to Light Theme" : "Switch to Dark Theme",
      hint: `Current: ${settings.theme}`,
      icon: settings.theme === "dark" ? Sun : Moon,
      onSelect: closeAnd(() => updateSettings({ theme: settings.theme === "dark" ? "light" : "dark" })),
    };

    const wsItems: PaletteItem[] = (workspaces ?? []).map((ws) => ({
      id: `ws-${ws.id}`,
      group: "Workspaces",
      label: `Workspace: ${ws.name}`,
      hint: ws.id === settings.workspaceId ? "Active" : undefined,
      icon: Layers,
      onSelect: closeAnd(() => updateSettings({ workspaceId: ws.id })),
    }));

    const repoItems: PaletteItem[] = (repositories ?? []).slice(0, 6).map((repo) => ({
      id: `repo-${repo.id}`,
      group: "Codebases",
      label: repo.name,
      hint: `${repo.files_count} files`,
      icon: FolderGit2,
      onSelect: closeAnd(() => navigate(`/repositories?repo=${encodeURIComponent(repo.id)}`)),
    }));

    const docItems: PaletteItem[] = (documents ?? []).slice(0, 6).map((doc) => ({
      id: `doc-${doc.doc_id}`,
      group: "Documents",
      label: doc.filename,
      hint: `${doc.chunks} chunks`,
      icon: FileText,
      onSelect: closeAnd(() => navigate("/documents")),
    }));

    const convItems: PaletteItem[] = conversations.slice(0, 8).map((conv) => ({
      id: `conv-${conv.id}`,
      group: "Conversations",
      label: conv.title,
      hint: "Chat",
      icon: MessageSquare,
      onSelect: closeAnd(() => navigate(`/chat/${conv.id}`)),
    }));

    return [...navItems, themeItem, ...wsItems, ...repoItems, ...docItems, ...convItems];
  }, [conversations, documents, navigate, repositories, settings.theme, settings.workspaceId, updateSettings, workspaces]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q) ||
        (item.hint?.toLowerCase().includes(q) ?? false)
    );
  }, [items, query]);

  const boundedIndex = filtered.length > 0 ? Math.min(activeIndex, filtered.length - 1) : 0;

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown" && filtered.length > 0) {
      e.preventDefault();
      setActiveIndex((boundedIndex + 1) % filtered.length);
    } else if (e.key === "ArrowUp" && filtered.length > 0) {
      e.preventDefault();
      setActiveIndex((boundedIndex - 1 + filtered.length) % filtered.length);
    } else if (e.key === "Enter" && filtered[boundedIndex]) {
      e.preventDefault();
      filtered[boundedIndex].onSelect();
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) {
          setQuery("");
          setActiveIndex(0);
        }
      }}
    >
      <DialogContent className="max-w-lg p-0 overflow-hidden">
        <DialogHeader className="sr-only">
          <DialogTitle>Command Palette</DialogTitle>
          <DialogDescription>Jump to pages, workspaces, documents, codebases, or conversations.</DialogDescription>
        </DialogHeader>
        <div className="flex items-center gap-2 border-b border-border px-3 py-2.5">
          <Search className="size-4 shrink-0 text-muted-foreground" />
          <Input
            autoFocus
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActiveIndex(0);
            }}
            onKeyDown={handleKeyDown}
            placeholder="Jump to screen, workspace, repository, document, or chat..."
            className="border-0 bg-transparent px-0 shadow-none focus-visible:ring-0"
          />
          <kbd className="rounded border border-border px-1.5 py-0.5 text-[10px] font-mono text-muted-foreground">
            ESC
          </kbd>
        </div>
        <ScrollArea className="max-h-80">
          <div className="flex flex-col gap-0.5 p-2">
            {filtered.length === 0 ? (
              <p className="py-8 text-center text-xs text-muted-foreground">
                No matching destinations or actions.
              </p>
            ) : (
              filtered.map((item, idx) => {
                const Icon = item.icon;
                const isSelected = idx === boundedIndex;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onMouseEnter={() => setActiveIndex(idx)}
                    onClick={item.onSelect}
                    className={cn(
                      "flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left text-sm transition-colors",
                      isSelected ? "bg-muted text-foreground" : "text-muted-foreground hover:text-foreground"
                    )}
                  >
                    <span className="flex items-center gap-2.5 min-w-0">
                      <Icon className="size-4 shrink-0 text-muted-foreground" />
                      <span className="truncate font-medium text-foreground">{item.label}</span>
                    </span>
                    <span className="flex items-center gap-2 shrink-0 text-[11px] text-muted-foreground">
                      <span>{item.group}</span>
                      {item.hint && (
                        <span className="rounded border border-border px-1.5 py-0.5 font-mono text-[10px]">
                          {item.hint}
                        </span>
                      )}
                    </span>
                  </button>
                );
              })
            )}
          </div>
        </ScrollArea>
      </DialogContent>
    </Dialog>
  );
}
