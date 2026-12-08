import { useEffect, useRef } from "react";
import { MessageSquare, Sparkles } from "lucide-react";
import type {
  ChatMessage as ChatMessageType,
  EvaluationScore,
  SourceInfo,
} from "@/api/types";
import { ChatMessage } from "./chat-message";

const STARTER_PROMPTS = [
  "Summarize key architecture choices with verifiable citations",
  "Where are authentication and upload validation handled?",
  "Trace how hybrid BM25 and vector retrieval are combined",
];

interface ChatThreadProps {
  messages: ChatMessageType[];
  onEvaluate?: (messageId: string, scores: EvaluationScore[]) => void;
  onRegenerate?: (prompt: string) => void;
  onSelectSource?: (index: number, source: SourceInfo) => void;
  onSelectPrompt?: (prompt: string) => void;
}

export function ChatThread({
  messages,
  onEvaluate,
  onRegenerate,
  onSelectSource,
  onSelectPrompt,
}: ChatThreadProps) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  return (
    <div ref={scrollRef} className="flex-1 overflow-y-auto bg-background">
      {messages.length === 0 ? (
        <div className="mx-auto flex h-full max-w-2xl flex-col items-center justify-center gap-5 px-6 text-center">
          <div className="flex size-10 items-center justify-center rounded-lg border border-border bg-card text-primary">
            <MessageSquare className="size-5" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-foreground">
              Ask grounded questions across your workspace
            </h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Every claim links back to exact PDF pages, document sections, or AST code lines.
            </p>
          </div>
          {onSelectPrompt && (
            <div className="flex w-full flex-col gap-2">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => onSelectPrompt(prompt)}
                  className="flex items-center gap-2.5 rounded-lg border border-border bg-card px-3.5 py-2.5 text-left text-xs text-foreground transition-colors hover:border-primary/50 hover:bg-muted/60"
                >
                  <Sparkles className="size-3.5 shrink-0 text-primary" />
                  <span>{prompt}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      ) : (
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-5 px-4 py-6">
          {messages.map((msg, idx) => {
            let prevUserPrompt: string | undefined;
            if (msg.role === "assistant" && onRegenerate) {
              for (let i = idx - 1; i >= 0; i -= 1) {
                if (messages[i].role === "user") {
                  prevUserPrompt = messages[i].content;
                  break;
                }
              }
            }
            return (
              <ChatMessage
                key={msg.id}
                message={msg}
                onEvaluate={onEvaluate}
                onRegenerate={
                  prevUserPrompt && onRegenerate
                    ? () => onRegenerate(prevUserPrompt)
                    : undefined
                }
                onSelectSource={onSelectSource}
              />
            );
          })}
        </div>
      )}
    </div>
  );
}
