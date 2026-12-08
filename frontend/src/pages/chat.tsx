/**
 * Chat page — main conversation interface with streaming responses.
 *
 * RAG Pipeline Position:
 *   Document -> Chunks -> Embeddings -> Vector Store -> RETRIEVAL -> GENERATION -> [CHAT PAGE]
 *                                                                                    ^^^
 *   This page is the user-facing entry point. It sends queries via WebSocket,
 *   receives streamed tokens, and displays source citations alongside answers.
 *
 * WHY: The page uses an optional :conversationId URL param to support both
 *      new chats (no ID) and resuming existing conversations (with ID).
 *      When an ID is present, we fetch the conversation history and populate
 *      the chat thread before allowing new messages.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { useParams, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { PanelRightClose, PanelRightOpen, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ChatThread } from "@/components/chat/chat-thread";
import { ChatInput } from "@/components/chat/chat-input";
import { SourcesPanel } from "@/components/chat/sources-panel";
import { useChat } from "@/hooks/use-chat";
import { useSettings } from "@/hooks/use-settings";
import { api } from "@/api/client";
import type { ChatMessage, EvaluationScore, SourceInfo, SourceMode } from "@/api/types";
import { cn } from "@/lib/utils";

const MIN_SOURCES_W = 200;
const MAX_SOURCES_W = 600;
const DEFAULT_SOURCES_W = 288;

export default function ChatPage() {
  // WHY: Optional conversationId from URL — undefined means "new chat",
  //      a value means "resume existing conversation".
  const { conversationId } = useParams<{ conversationId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialQueryParam = searchParams.get("q") ?? "";
  const [draftPrompt, setDraftPrompt] = useState(initialQueryParam);
  const [highlightedChunkId, setHighlightedChunkId] = useState<string | null>(null);
  const {
    messages,
    sources,
    isStreaming,
    sendMessage,
    stopStreaming,
    clearChat,
    loadMessages,
    updateEvaluation,
  } = useChat();
  const { settings, update: updateSettings } = useSettings();
  const [sourcesWidth, setSourcesWidth] = useState(DEFAULT_SOURCES_W);
  const [sourcesOpen, setSourcesOpen] = useState(() =>
    typeof window === "undefined" ? true : window.innerWidth >= 768
  );
  const dragging = useRef(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 767px)");
    const onChange = (e: MediaQueryListEvent) => {
      if (e.matches) setSourcesOpen(false);
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  const handleSelectSource = useCallback((_index: number, source: SourceInfo) => {
    setSourcesOpen(true);
    setHighlightedChunkId(source.chunk_id);
  }, []);

  // PATTERN: Conditional query — only fetch conversation data when we have
  //          a conversationId. This avoids a wasted API call on the "new chat" page.
  const { data: conversationData } = useQuery({
    queryKey: ["conversation", conversationId],
    queryFn: () => api.getConversation(conversationId!),
    enabled: !!conversationId,
  });

  // WHY: Track which conversation data we've already loaded into the chat
  //      thread to avoid infinite re-render loops. Without this, clearChat
  //      and loadMessages ping-pong setState calls.
  const loadedDataRef = useRef<string | null>(null);

  // Clear chat when navigating to a different conversation
  useEffect(() => {
    loadedDataRef.current = null;
    clearChat();
  }, [conversationId]); // eslint-disable-line react-hooks/exhaustive-deps

  // BUG FIX: Ref reads/writes used to happen during render, which React 19
  //          (and the react-hooks/refs lint) flags — refs are effect-only.
  //          Moving the load into useEffect preserves the same "load once
  //          per conversation id" semantics via the loadedDataRef gate.
  useEffect(() => {
    if (
      conversationData &&
      conversationData.id === conversationId &&
      loadedDataRef.current !== conversationData.id
    ) {
      loadedDataRef.current = conversationData.id;
      const msgs: ChatMessage[] = conversationData.messages.map((m) => ({
        id: m.id,
        role: m.role as "user" | "assistant",
        content: m.content,
        sources: m.sources,
      }));
      loadMessages(msgs);
    }
  }, [conversationData, conversationId]); // eslint-disable-line react-hooks/exhaustive-deps

  // PATTERN: Pass conversationId, workspaceId, and sourceMode to sendMessage.
  function handleSend(query: string) {
    if (draftPrompt) setDraftPrompt("");
    if (searchParams.has("q")) setSearchParams({});
    sendMessage(
      query,
      settings.model,
      settings.topK,
      conversationId,
      settings.workspaceId,
      settings.sourceMode
    );
  }

  // WHY: Delegate evaluation score persistence to the useChat hook so the
  //      message state stays the single source of truth for evaluation data.
  const handleEvaluate = useCallback(
    (messageId: string, scores: EvaluationScore[]) => {
      updateEvaluation(messageId, scores);
    },
    [updateEvaluation]
  );

  // PATTERN: Derive the most recent evaluation from the message list so the
  //          SourcesPanel always reflects the last completed answer — no
  //          separate state needed.
  const latestEvaluation = [...messages].reverse().find(
    (m) => m.role === "assistant" && m.evaluation && m.evaluation.length > 0
  )?.evaluation;

  // --- Resizable sources panel drag handling ---
  const onPointerDown = useCallback((e: React.PointerEvent) => {
    e.preventDefault();
    dragging.current = true;
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
  }, []);

  const onPointerMove = useCallback((e: React.PointerEvent) => {
    if (!dragging.current || !containerRef.current) return;
    const rect = containerRef.current.getBoundingClientRect();
    const newWidth = rect.right - e.clientX;
    setSourcesWidth(Math.max(MIN_SOURCES_W, Math.min(MAX_SOURCES_W, newWidth)));
  }, []);

  const onPointerUp = useCallback(() => {
    dragging.current = false;
    document.body.style.cursor = "";
    document.body.style.userSelect = "";
  }, []);

  return (
    <div ref={containerRef} className="relative flex h-full">
      {/* Chat column — grows to fill */}
      <div className="flex flex-1 min-w-0 flex-col overflow-hidden">
        {/* Chat header */}
        <div className="flex h-[50px] items-center justify-between border-b border-border bg-card px-4">
          <div className="flex items-center gap-3">
            <h1 className="text-base font-semibold">Chat</h1>
            <div className="flex rounded-md border border-border bg-muted p-0.5 text-xs">
              {(
                [
                  { value: "all", label: "All" },
                  { value: "document", label: "Docs" },
                  { value: "repository", label: "Code" },
                  { value: "auto", label: "Auto" },
                ] as const
              ).map((mode) => {
                const active = settings.sourceMode === mode.value;
                return (
                  <button
                    key={mode.value}
                    type="button"
                    onClick={() => updateSettings({ sourceMode: mode.value as SourceMode })}
                    className={cn(
                      "relative rounded px-2 py-0.5 font-medium transition-colors",
                      active ? "text-foreground" : "text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {active && (
                      <motion.span
                        layoutId="chat-source-mode-pill"
                        transition={{ type: "spring", duration: 0.22, bounce: 0.15 }}
                        className="absolute inset-0 rounded bg-background shadow-xs"
                      />
                    )}
                    <span className="relative z-10">{mode.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
          <div className="flex items-center gap-1">
            {messages.length > 0 && (
              <Button
                variant="ghost"
                size="sm"
                onClick={clearChat}
                className="text-muted-foreground hover:text-destructive hover:bg-destructive/10 transition-colors"
              >
                <Trash2 className="mr-1.5 size-3.5" />
                Clear
              </Button>
            )}
            {!sourcesOpen && (
              <button
                aria-label="Show sources"
                className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
                onClick={() => setSourcesOpen(true)}
                title="Show sources"
              >
                <PanelRightOpen className="size-4" />
              </button>
            )}
          </div>
        </div>
        {/* Chat content */}
        <ChatThread
          messages={messages}
          onEvaluate={handleEvaluate}
          onRegenerate={isStreaming ? undefined : handleSend}
          onSelectSource={handleSelectSource}
          onSelectPrompt={(prompt) => handleSend(prompt)}
        />
        <ChatInput
          key={draftPrompt || "empty"}
          prefill={draftPrompt}
          onSend={handleSend}
          onStop={stopStreaming}
          disabled={isStreaming}
          isStreaming={isStreaming}
        />
      </div>

      {/* Draggable divider (desktop only) */}
      {sourcesOpen && (
        <div
          className="hidden md:block w-[3px] cursor-col-resize bg-border hover:bg-primary/50 active:bg-primary transition-colors"
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
        />
      )}

      {/* Mobile backdrop for Sources drawer */}
      {sourcesOpen && (
        <div
          aria-hidden="true"
          onClick={() => setSourcesOpen(false)}
          className="fixed inset-0 z-20 bg-black/40 md:hidden"
        />
      )}

      {/* Sources column — full overlay drawer on <md, resizable pane on md+ */}
      <div
        className={cn(
          "flex flex-col overflow-hidden border-l border-border bg-card text-card-foreground transition-all duration-200 ease-out",
          sourcesOpen
            ? "fixed inset-y-0 right-0 z-30 w-[min(88vw,360px)] shadow-lg md:static md:z-auto md:w-auto md:shadow-none"
            : "w-0 min-w-0 border-l-0 pointer-events-none"
        )}
        style={sourcesOpen ? { ["--sources-w" as string]: `${sourcesWidth}px`, minWidth: undefined } : undefined}
      >
        <div
          className="flex h-full flex-col overflow-hidden md:w-[var(--sources-w)]"
          style={sourcesOpen ? { width: undefined } : { width: 0 }}
        >
        {/* Sources header */}
        <div className="flex h-[50px] items-center justify-between px-4 border-b border-border shrink-0">
          <h2 className="text-base font-semibold whitespace-nowrap text-foreground">Sources</h2>
          <button
            type="button"
            aria-label="Close sources"
            onClick={() => setSourcesOpen(false)}
            className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
            title="Close sources"
          >
            <PanelRightClose className="size-4" />
          </button>
        </div>
        {/* Sources content */}
        <div className="flex flex-1 overflow-hidden">
          <SourcesPanel
            sources={sources}
            evaluation={latestEvaluation}
            highlightedChunkId={highlightedChunkId}
            onClearHighlight={() => setHighlightedChunkId(null)}
          />
        </div>
        </div>
      </div>
    </div>
  );
}
