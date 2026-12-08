/**
 * Sidebar — conversation list, navigation, and settings.
 *
 * RAG Pipeline Position:
 *   This is a NAVIGATION component. It sits outside the pipeline but provides
 *   the primary interface for managing conversations (create, rename, pin,
 *   export, share, delete) and configuring retrieval settings (model, top-k).
 *
 * Layout (top to bottom):
 *   1. Logo/brand area with collapse toggle
 *   2. "+ New Chat" button
 *   3. Search input (debounced 300ms)
 *   4. Scrollable conversation list grouped by: Pinned, Today, Yesterday, This Week, Older
 *   5. Navigation links (Upload, Documents)
 *   6. Settings (Model dropdown, Top-K slider)
 *   7. Collection stats
 *
 * WHY: Conversations replace the old "Chat" nav link. Each conversation item
 *      is clickable to navigate to /chat/:id, with a context menu for actions.
 */

import { useEffect, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router";
import {
  BarChart3,
  Database,
  FileText,
  FolderGit2,
  FolderOpen,
  LayoutDashboard,
  MoreHorizontal,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Pin,
  PinOff,
  Plus,
  Search,
  Settings,
  Share2,
  Trash2,
  Upload,
  Download,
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
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Tooltip,
  TooltipTrigger,
  TooltipContent,
} from "@/components/ui/tooltip";
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu";
import { useDocuments } from "@/hooks/use-documents";
import { useConversations } from "@/hooks/use-conversations";
import { api } from "@/api/client";
import { OPEN_PALETTE_EVENT } from "./command-palette";
import { cn } from "@/lib/utils";
import type { ConversationSummary } from "@/api/types";

// --- Navigation items (Chat is replaced by conversation list) ---

const NAV_ITEMS = [
  { to: "/overview", label: "Overview", icon: LayoutDashboard },
  { to: "/upload", label: "Upload", icon: Upload },
  { to: "/documents", label: "Documents", icon: FolderOpen },
  { to: "/repositories", label: "Codebases", icon: FolderGit2 },
  { to: "/eval", label: "Evaluation", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
] as const;

// --- Date grouping helper ---

/**
 * Groups conversations into time-based categories for the sidebar.
 *
 * WHY: Users expect recent conversations at the top. Grouping by relative
 *      time (Today, Yesterday, This Week, Older) matches the pattern from
 *      ChatGPT and similar UIs — familiar and scannable.
 *
 * PATTERN: Pinned conversations always appear first regardless of date.
 *          Within each group, conversations are sorted by updated_at descending
 *          (most recent first) since that's the API default.
 */
function groupByDate(conversations: ConversationSummary[]) {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const yesterday = new Date(today.getTime() - 86400000);
  const weekAgo = new Date(today.getTime() - 7 * 86400000);

  const groups: { label: string; items: ConversationSummary[] }[] = [];
  const pinned = conversations.filter((c) => c.pinned);
  const unpinned = conversations.filter((c) => !c.pinned);

  if (pinned.length) groups.push({ label: "Pinned", items: pinned });

  const todayItems = unpinned.filter((c) => new Date(c.updated_at) >= today);
  const yesterdayItems = unpinned.filter((c) => {
    const d = new Date(c.updated_at);
    return d >= yesterday && d < today;
  });
  const weekItems = unpinned.filter((c) => {
    const d = new Date(c.updated_at);
    return d >= weekAgo && d < yesterday;
  });
  const olderItems = unpinned.filter(
    (c) => new Date(c.updated_at) < weekAgo,
  );

  if (todayItems.length) groups.push({ label: "Today", items: todayItems });
  if (yesterdayItems.length)
    groups.push({ label: "Yesterday", items: yesterdayItems });
  if (weekItems.length) groups.push({ label: "This Week", items: weekItems });
  if (olderItems.length) groups.push({ label: "Older", items: olderItems });

  return groups;
}

/**
 * Formats a date as a relative timestamp (e.g., "2h ago", "3d ago").
 *
 * WHY: Relative timestamps are more immediately useful than absolute dates
 *      in a sidebar where screen space is limited.
 */
function relativeTime(dateStr: string): string {
  const now = Date.now();
  const then = new Date(dateStr).getTime();
  const diffMs = now - then;
  const diffMin = Math.floor(diffMs / 60000);

  if (diffMin < 1) return "now";
  if (diffMin < 60) return `${diffMin}m ago`;

  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;

  const diffDay = Math.floor(diffHr / 24);
  if (diffDay < 30) return `${diffDay}d ago`;

  const diffMonth = Math.floor(diffDay / 30);
  return `${diffMonth}mo ago`;
}

export function Sidebar() {
  const [expanded, setExpanded] = useState(() =>
    typeof window === "undefined" ? true : window.innerWidth >= 768
  );

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 767px)");
    const onChange = (e: MediaQueryListEvent) => {
      if (e.matches) setExpanded(false);
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);
  const { data: documents } = useDocuments();
  const { conversations, create, remove, update } = useConversations();
  const navigate = useNavigate();
  const location = useLocation();

  const [searchQuery, setSearchQuery] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<ConversationSummary | null>(null);
  const [renameTarget, setRenameTarget] = useState<ConversationSummary | null>(null);
  const [renameTitle, setRenameTitle] = useState("");
  const [searchResults, setSearchResults] = useState<
    ConversationSummary[] | null
  >(null);

  // BUG FIX: Previously called `setSearchResults(null)` synchronously when
  //          the query was empty, which triggers the react-hooks/set-state-
  //          in-effect cascade warning. Instead we derive "should we show
  //          search results?" at render time (see `displayConversations`
  //          below) and only run the fetch when the query is non-empty.
  useEffect(() => {
    if (!searchQuery.trim()) return;
    const timer = setTimeout(async () => {
      try {
        const results = await api.searchConversations(searchQuery);
        setSearchResults(results);
      } catch {
        setSearchResults([]);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  // PATTERN: Derive active conversation ID from the current URL path.
  //          The sidebar renders at the layout level (parent of all routes),
  //          so we parse location.pathname rather than relying on useParams
  //          which only works inside the matched route.
  const activeConversationId = location.pathname.startsWith("/chat/")
    ? location.pathname.split("/chat/")[1]
    : undefined;

  // --- Conversation list data ---
  // WHY: Show search results only while the query is active. Clearing
  //      searchResults on empty-query would require a setState-in-effect,
  //      which lint (rightly) flags as a cascading render.
  const displayConversations =
    searchQuery.trim() && searchResults ? searchResults : conversations;
  const groups = groupByDate(displayConversations);

  // --- Collection stats ---
  const totalChunks =
    documents?.reduce((acc, doc) => acc + doc.chunks, 0) ?? 0;

  // --- Action handlers ---

  async function handleNewChat() {
    const result = await create();
    navigate(`/chat/${result.id}`);
  }

  function handleRename(conv: ConversationSummary) {
    setRenameTarget(conv);
    setRenameTitle(conv.title);
  }

  function submitRename(e: React.FormEvent) {
    e.preventDefault();
    if (!renameTarget) return;
    if (renameTitle.trim() && renameTitle.trim() !== renameTarget.title) {
      update({ id: renameTarget.id, patch: { title: renameTitle.trim() } });
    }
    setRenameTarget(null);
  }

  function handleTogglePin(conv: ConversationSummary) {
    update({ id: conv.id, patch: { pinned: !conv.pinned } });
  }

  async function handleExport(conv: ConversationSummary) {
    try {
      const text = await api.exportConversation(conv.id);
      // WHY: Create a temporary download link via Blob + URL.createObjectURL.
      //      This avoids needing a server-side file download endpoint.
      const blob = new Blob([text], { type: "text/markdown" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${conv.title.replace(/[^a-zA-Z0-9]/g, "_")}.md`;
      a.click();
      URL.revokeObjectURL(url);
      toast.success("Conversation exported");
    } catch {
      toast.error("Failed to export conversation");
    }
  }

  async function handleShare(conv: ConversationSummary) {
    try {
      const { share_url } = await api.shareConversation(conv.id);
      await navigator.clipboard.writeText(share_url);
      toast.success("Share link copied to clipboard");
    } catch {
      toast.error("Failed to share conversation");
    }
  }

  function handleDelete(conv: ConversationSummary) {
    setDeleteTarget(conv);
  }

  function confirmDelete() {
    if (!deleteTarget) return;
    remove(deleteTarget.id);
    if (activeConversationId === deleteTarget.id) {
      navigate("/chat");
    }
    setDeleteTarget(null);
  }

  return (
    <aside
      data-slot="sidebar"
      className={cn(
        "flex h-dvh flex-col bg-sidebar text-sidebar-foreground border-r border-sidebar-border transition-all duration-200",
        expanded ? "w-60" : "w-14",
      )}
    >
      {/* Brand header + collapse toggle */}
      <div
        className={cn(
          "flex h-12 shrink-0 items-center px-3 border-b border-sidebar-border",
          expanded ? "justify-between" : "justify-center",
        )}
      >
        {expanded && (
          <Link
            to="/overview"
            className="flex items-center gap-1.5 text-sm font-semibold tracking-tight text-sidebar-foreground hover:opacity-90 transition-opacity"
          >
            <span>Cite<span className="text-sidebar-primary">Vault</span></span>
          </Link>
        )}
        <button
          type="button"
          aria-label={expanded ? "Collapse sidebar" : "Expand sidebar"}
          className="rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-foreground"
          onClick={() => setExpanded((prev) => !prev)}
        >
          {expanded ? (
            <PanelLeftClose className="size-4" />
          ) : (
            <PanelLeftOpen className="size-4" />
          )}
        </button>
      </div>

      {/* Primary actions */}
      {expanded ? (
        <div className="flex flex-col gap-1.5 p-2.5 border-b border-sidebar-border">
          <Button
            variant="default"
            size="sm"
            className="w-full justify-start gap-2 h-8 text-xs font-medium"
            onClick={handleNewChat}
          >
            <Plus className="size-3.5" />
            New Chat
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="w-full justify-between px-2 h-7 text-xs text-muted-foreground hover:text-sidebar-foreground hover:bg-sidebar-accent"
            onClick={() => window.dispatchEvent(new Event(OPEN_PALETTE_EVENT))}
          >
            <span className="flex items-center gap-2">
              <Search className="size-3.5" />
              Quick Search
            </span>
            <kbd className="rounded border border-sidebar-border px-1 text-[10px] font-mono">
              Ctrl+K
            </kbd>
          </Button>
        </div>
      ) : (
        <div className="flex justify-center p-2 border-b border-sidebar-border">
          <Tooltip>
            <TooltipTrigger
              render={
                <button
                  type="button"
                  aria-label="New Chat"
                  className="rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-foreground"
                  onClick={handleNewChat}
                />
              }
            >
              <Plus className="size-4" />
            </TooltipTrigger>
            <TooltipContent side="right">New Chat</TooltipContent>
          </Tooltip>
        </div>
      )}

      {/* Primary Navigation */}
      <nav className="flex flex-col gap-0.5 p-2 border-b border-sidebar-border">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
          const link = (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                  !expanded && "justify-center px-0",
                  isActive
                    ? "bg-sidebar-accent text-sidebar-foreground"
                    : "text-muted-foreground hover:text-sidebar-foreground hover:bg-sidebar-accent/60",
                )
              }
            >
              <Icon className="size-4 shrink-0" />
              {expanded && <span>{label}</span>}
            </NavLink>
          );

          if (!expanded) {
            return (
              <Tooltip key={to}>
                <TooltipTrigger render={link} />
                <TooltipContent side="right">{label}</TooltipContent>
              </Tooltip>
            );
          }

          return link;
        })}
      </nav>

      {/* Search chats */}
      {expanded && (
        <div className="px-2.5 pt-2.5 pb-1">
          <div className="relative">
            <Search className="absolute left-2 top-1/2 -translate-y-1/2 size-3 text-muted-foreground" />
            <Input
              placeholder="Filter chats..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="h-7 border-sidebar-border bg-background/60 pl-6.5 text-xs text-sidebar-foreground placeholder:text-muted-foreground"
            />
          </div>
        </div>
      )}

      {/* Scrollable conversation list */}
      {expanded ? (
        <ScrollArea className="flex-1 min-h-0">
          <div className="flex flex-col gap-1 p-2">
            {groups.length === 0 && (
              <p className="text-xs text-muted-foreground text-center py-4">
                {searchQuery ? "No matching chats" : "No chats yet"}
              </p>
            )}
            {groups.map((group) => (
              <div key={group.label} className="mb-2">
                <span className="px-2 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                  {group.label}
                </span>
                <div className="flex flex-col gap-0.5 mt-1">
                  {group.items.map((conv) => (
                    <ConversationItem
                      key={conv.id}
                      conversation={conv}
                      isActive={activeConversationId === conv.id}
                      onNavigate={() => navigate(`/chat/${conv.id}`)}
                      onRename={() => handleRename(conv)}
                      onTogglePin={() => handleTogglePin(conv)}
                      onExport={() => handleExport(conv)}
                      onShare={() => handleShare(conv)}
                      onDelete={() => handleDelete(conv)}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
        </ScrollArea>
      ) : (
        <div className="flex-1" />
      )}

      {/* Compact index summary footer */}
      {expanded && documents && (
        <div className="flex items-center justify-between border-t border-sidebar-border px-3 py-2 text-[11px] text-muted-foreground tabular-nums">
          <span className="inline-flex items-center gap-1">
            <FileText className="size-3" />
            {documents.length} docs
          </span>
          <span className="inline-flex items-center gap-1">
            <Database className="size-3" />
            {totalChunks} chunks
          </span>
        </div>
      )}
      <Dialog open={deleteTarget !== null} onOpenChange={(open) => { if (!open) setDeleteTarget(null); }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete Conversation</DialogTitle>
            <DialogDescription>
              Are you sure you want to delete{" "}
              <strong>{deleteTarget?.title}</strong>? This will remove all
              messages and sources. This action cannot be undone.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              Cancel
            </Button>
            <Button variant="destructive" onClick={confirmDelete}>
              Delete
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={renameTarget !== null} onOpenChange={(open) => { if (!open) setRenameTarget(null); }}>
        <DialogContent>
          <form onSubmit={submitRename}>
            <DialogHeader>
              <DialogTitle>Rename Conversation</DialogTitle>
              <DialogDescription>
                Update the sidebar title for this conversation.
              </DialogDescription>
            </DialogHeader>
            <div className="py-4">
              <Input
                autoFocus
                placeholder="Conversation title"
                value={renameTitle}
                onChange={(e) => setRenameTitle(e.target.value)}
              />
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setRenameTarget(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={!renameTitle.trim()}>
                Save
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </aside>
  );
}

// --- Conversation list item with context menu ---

/**
 * Individual conversation item in the sidebar list.
 *
 * WHY: Extracted as a separate component to keep the sidebar readable and
 *      to isolate hover state management (the "..." menu button only appears
 *      on hover, matching the ChatGPT sidebar pattern).
 */
interface ConversationItemProps {
  conversation: ConversationSummary;
  isActive: boolean;
  onNavigate: () => void;
  onRename: () => void;
  onTogglePin: () => void;
  onExport: () => void;
  onShare: () => void;
  onDelete: () => void;
}

function ConversationItem({
  conversation,
  isActive,
  onNavigate,
  onRename,
  onTogglePin,
  onExport,
  onShare,
  onDelete,
}: ConversationItemProps) {
  return (
    <div
      className={cn(
        "group relative flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm cursor-pointer transition-colors",
        isActive
          ? "bg-sidebar-primary/15 text-sidebar-primary"
          : "text-muted-foreground hover:text-sidebar-foreground hover:bg-sidebar-accent",
      )}
      onClick={onNavigate}
    >
      {/* Conversation title and timestamp */}
      <div className="flex-1 min-w-0">
        <div className="truncate text-xs font-medium leading-snug">
          {conversation.title.length > 40
            ? conversation.title.slice(0, 40) + "..."
            : conversation.title}
        </div>
        <div className="text-[10px] text-muted-foreground mt-0.5">
          {relativeTime(conversation.updated_at)}
        </div>
      </div>

      {/* Context menu — visible on hover */}
      <div
        className="opacity-0 group-hover:opacity-100 focus-within:opacity-100 transition-opacity shrink-0"
        onClick={(e) => e.stopPropagation()}
      >
        <DropdownMenu>
          <DropdownMenuTrigger
            render={
              <Button
                variant="ghost"
                size="icon-xs"
                aria-label={`Actions for ${conversation.title}`}
                className="size-5 text-muted-foreground hover:text-sidebar-foreground"
              />
            }
          >
            <MoreHorizontal className="size-3" />
          </DropdownMenuTrigger>
          <DropdownMenuContent side="right" sideOffset={8}>
            <DropdownMenuItem onClick={onRename}>
              <Pencil className="size-3.5" />
              Rename
            </DropdownMenuItem>
            <DropdownMenuItem onClick={onTogglePin}>
              {conversation.pinned ? (
                <>
                  <PinOff className="size-3.5" />
                  Unpin
                </>
              ) : (
                <>
                  <Pin className="size-3.5" />
                  Pin
                </>
              )}
            </DropdownMenuItem>
            <DropdownMenuItem onClick={onExport}>
              <Download className="size-3.5" />
              Export
            </DropdownMenuItem>
            <DropdownMenuItem onClick={onShare}>
              <Share2 className="size-3.5" />
              Share
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem variant="destructive" onClick={onDelete}>
              <Trash2 className="size-3.5" />
              Delete
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  );
}
