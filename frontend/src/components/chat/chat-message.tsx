import { useRef, useState } from "react";
import { motion } from "motion/react";
import { Check, Copy, RotateCcw } from "lucide-react";
import type {
  ChatMessage as ChatMessageType,
  EvaluationScore,
  SourceInfo,
} from "@/api/types";
import { cn } from "@/lib/utils";
import { ThinkingPanel } from "./thinking-panel";
import { MarkdownRenderer } from "./markdown-renderer";
import { EvaluationBadge } from "./evaluation-badge";
import { TelemetryFooter } from "./telemetry-footer";

// WHY removed TypingIndicator: The bouncing-dots placeholder used to show
// for the brief window between sending a query and the first server event.
// That visual slot is now owned by the ThinkingPanel — as soon as an
// assistant message is created, the panel renders a shimmering "Thinking"
// header that morphs into the live reasoning stream. The reasoning IS the
// loading indicator now.

interface ChatMessageProps {
  message: ChatMessageType;
  onEvaluate?: (messageId: string, scores: EvaluationScore[]) => void;
  onRegenerate?: () => void;
  onSelectSource?: (index: number, source: SourceInfo) => void;
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  const [hovered, setHovered] = useState(false);
  // BUG FIX: Previously held the timeout handle in a useState tuple and
  //          mutated tuple[0] directly, which lint flags as invalid state
  //          mutation. A ref is the right primitive for "mutable, does
  //          not trigger render" values like timeout handles.
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  function handleCopy() {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  function handleMouseEnter() {
    if (timerRef.current) clearTimeout(timerRef.current);
    setHovered(true);
  }

  function handleMouseLeave() {
    timerRef.current = setTimeout(() => setHovered(false), 2500);
  }

  return (
    <button
      onClick={handleCopy}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      className={cn(
        "p-1.5 rounded-md transition-all duration-200 border border-border text-muted-foreground hover:text-foreground hover:bg-muted",
        hovered || copied ? "opacity-100" : "opacity-0 group-hover/msg:opacity-100"
      )}
      title="Copy to clipboard"
    >
      {copied ? (
        <Check className="size-3.5 text-emerald-500" />
      ) : (
        <Copy className="size-3.5" />
      )}
    </button>
  );
}

export function ChatMessage({
  message,
  onEvaluate,
  onRegenerate,
  onSelectSource,
}: ChatMessageProps) {
  const isUser = message.role === "user";
  // A freshly spawned assistant message has statusLog=[] (defined) even
  // before any event arrives. Persisted messages loaded from history have
  // statusLog=undefined — we use that distinction to decide whether to show
  // the live Thinking panel as the loading indicator vs. skipping it
  // entirely for a completed historical answer.
  const isLiveAssistant = !isUser && message.statusLog !== undefined;
  const hasAnswer = message.content !== "";

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.16, ease: "easeOut" }}
      className={cn("group/msg flex flex-col gap-1", isUser ? "items-end" : "items-start")}
    >
      <span className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
        {isUser ? "You" : "Assistant"}
      </span>

      {(isUser || hasAnswer || isLiveAssistant) && (
        <div
          className={cn(
            "relative",
            // BUG FIX: User bubbles hug their content (max-w + implicit shrink).
            //          Assistant bubbles used the same sizing, which made the
            //          Thinking header pill — and its absolute dropdown that
            //          inherits `left-0 right-0` — shrink to the word
            //          "Thinking". `w-full` stretches the wrapper to its 97%
            //          cap so the header, dropdown, and streamed answer all
            //          share the same width and left edge.
            isUser ? "max-w-[75%]" : "w-full max-w-[97%]"
          )}
        >
          {/* Thinking panel — same width container as the answer bubble */}
          {isLiveAssistant && (
            <ThinkingPanel
              statusLog={message.statusLog}
              reasoning={message.reasoning}
              thinkingSeconds={message.thinkingSeconds}
              streamDone={message.streamDone}
            />
          )}

          {/* Answer bubble */}
          {(hasAnswer || isUser) && (
            <div
              className={cn(
                "relative rounded-xl px-4 py-3",
                isUser
                  ? "bg-primary text-sm leading-relaxed text-primary-foreground rounded-br-sm"
                  : "bg-card text-card-foreground border border-border rounded-bl-sm shadow-sm"
              )}
            >
              {!isUser && hasAnswer && (
                <div className="absolute top-2 right-2 flex items-center gap-1">
                  {onRegenerate && message.streamDone !== false && (
                    <button
                      type="button"
                      onClick={onRegenerate}
                      aria-label="Regenerate response"
                      title="Regenerate response"
                      className="rounded-md border border-border p-1.5 text-muted-foreground opacity-0 transition-opacity hover:bg-muted hover:text-foreground group-hover/msg:opacity-100"
                    >
                      <RotateCcw className="size-3.5" />
                    </button>
                  )}
                  <CopyButton text={message.content} />
                </div>
              )}
              {isUser ? (
                <span className="whitespace-pre-wrap">{message.content}</span>
              ) : (
                <>
                  <MarkdownRenderer
                    content={message.content}
                    sources={message.sources}
                    onSelectCitation={onSelectSource}
                  />
                  {message.sources && message.sources.length > 0 && onSelectSource && (
                    <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-border/70 pt-2.5">
                      <span className="text-[10px] font-medium uppercase tracking-wider text-muted-foreground">
                        Sources
                      </span>
                      {message.sources.slice(0, 5).map((src, idx) => {
                        const label = src.file_path ?? src.filename ?? `Source ${idx + 1}`;
                        const lineSuffix =
                          src.start_line != null
                            ? `:L${src.start_line}${src.end_line && src.end_line !== src.start_line ? `-${src.end_line}` : ""}`
                            : src.page_number != null
                              ? ` p.${src.page_number}`
                              : "";
                        return (
                          <button
                            key={`${src.chunk_id}-${idx}`}
                            type="button"
                            onClick={() => onSelectSource(idx, src)}
                            className="inline-flex max-w-[220px] items-center gap-1 truncate rounded-md border border-border bg-muted/60 px-2 py-0.5 font-mono text-[11px] text-foreground transition-colors hover:border-primary/50 hover:bg-primary/10 hover:text-primary"
                          >
                            <span className="text-primary">[{idx + 1}]</span>
                            <span className="truncate">
                              {label}
                              {lineSuffix}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </>
              )}
            </div>
          )}
          {isUser && hasAnswer && (
            <div className="mt-1 flex justify-end">
              <CopyButton text={message.content} />
            </div>
          )}
        </div>
      )}

      {/* TelemetryFooter — muted one-liner: Retrieve · Generate · Tokens · Cost.
          Only renders once telemetry arrives (after the "done" WebSocket event)
          and only on assistant messages. Purely additive; does not affect layout
          of surrounding elements. */}
      {!isUser && message.telemetry ? (
        <TelemetryFooter telemetry={message.telemetry} />
      ) : null}

      {/* PATTERN: EvaluationBadge is shown only after streaming completes
          (streamDone=true) so it doesn't flash up mid-response. The badge
          triggers the LLM-as-judge evaluation call on first render and
          surfaces faithfulness/relevancy/precision scores. */}
      {!isUser && hasAnswer && message.streamDone && (
        <EvaluationBadge
          messageId={message.id}
          evaluation={message.evaluation}
          onEvaluationComplete={(scores) => onEvaluate?.(message.id, scores)}
        />
      )}
    </motion.div>
  );
}
