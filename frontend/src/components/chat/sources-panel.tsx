import { useEffect, useRef, useState } from "react";
import { motion } from "motion/react";
import { useNavigate } from "react-router";
import { Code2, ExternalLink, FileText } from "lucide-react";
import type { SourceInfo, EvaluationScore } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { EvaluationSection } from "./evaluation-section";
import {
  Collapsible,
  CollapsibleTrigger,
  CollapsibleContent,
} from "@/components/ui/collapsible";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";

interface SourcesPanelProps {
  sources: SourceInfo[];
  evaluation?: EvaluationScore[];
  highlightedChunkId?: string | null;
  onClearHighlight?: () => void;
}

function scoreColor(score: number): "default" | "secondary" | "destructive" {
  if (score >= 0.45) return "default";
  if (score >= 0.25) return "secondary";
  return "destructive";
}

export function SourcesPanel({
  sources,
  evaluation,
  highlightedChunkId,
  onClearHighlight,
}: SourcesPanelProps) {
  const navigate = useNavigate();
  const [manualExpandedIndex, setManualExpandedIndex] = useState<number | null>(
    sources.length > 0 ? 0 : null
  );
  const itemRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const highlightedIndex = highlightedChunkId
    ? sources.findIndex((s) => s.chunk_id === highlightedChunkId)
    : -1;
  const activeExpandedIndex =
    highlightedIndex >= 0 ? highlightedIndex : manualExpandedIndex;

  useEffect(() => {
    if (!highlightedChunkId) return;
    const node = itemRefs.current[highlightedChunkId];
    if (node) {
      node.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [highlightedChunkId]);

  if (sources.length === 0) {
    return (
      <div className="flex flex-1 flex-col overflow-hidden">
        {evaluation && evaluation.length > 0 && (
          <EvaluationSection evaluation={evaluation} />
        )}
        <div className="flex h-full flex-col items-center justify-center gap-3 px-4 text-center">
          <FileText className="size-9 text-muted-foreground/40" />
          <p className="text-xs text-muted-foreground">
            Verifiable citations appear here after a query.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-1 flex-col overflow-hidden">
      {evaluation && evaluation.length > 0 && (
        <EvaluationSection evaluation={evaluation} />
      )}
      <ScrollArea className="flex-1">
        <div className="flex flex-col gap-2 p-3">
          {sources.map((source, idx) => {
            const isCode = source.source_kind === "repository" && source.file_path;
            const isHighlighted = highlightedChunkId === source.chunk_id;
            const lineLabel =
              source.start_line != null
                ? source.end_line && source.end_line !== source.start_line
                  ? `L${source.start_line}-${source.end_line}`
                  : `L${source.start_line}`
                : null;

            return (
              <motion.div
                key={`${source.doc_id}-${source.chunk_id}`}
                ref={(el) => {
                  itemRefs.current[source.chunk_id] = el;
                }}
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.15, delay: Math.min(idx, 5) * 0.03, ease: "easeOut" }}
              >
                <Collapsible
                  open={activeExpandedIndex === idx}
                  onOpenChange={(open) => {
                    onClearHighlight?.();
                    setManualExpandedIndex(open ? idx : null);
                  }}
                >
                  <CollapsibleTrigger
                    className={cn(
                      "flex w-full items-center gap-2 rounded-lg border px-3 py-2 text-left text-sm text-card-foreground transition-colors hover:border-primary/60 hover:bg-muted",
                      isHighlighted
                        ? "border-primary bg-primary/10 ring-2 ring-primary/30"
                        : "border-border bg-card"
                    )}
                  >
                    <span className="font-mono text-[10px] font-semibold text-primary">
                      [{idx + 1}]
                    </span>
                    {isCode ? (
                      <Code2 className="size-3.5 shrink-0 text-primary" />
                    ) : (
                      <FileText className="size-3.5 shrink-0 text-muted-foreground" />
                    )}
                    <span className="flex-1 truncate font-mono text-xs">
                      {source.file_path ?? source.filename ?? "Unknown source"}
                    </span>
                    {source.page_number != null && (
                      <Badge variant="outline" className="text-[10px] font-mono tabular-nums">
                        p.{source.page_number}
                      </Badge>
                    )}
                    {lineLabel && (
                      <Badge variant="outline" className="text-[10px] font-mono tabular-nums">
                        {lineLabel}
                      </Badge>
                    )}
                    <Badge variant={scoreColor(source.score)} className="tabular-nums">
                      {source.score.toFixed(2)}
                    </Badge>
                  </CollapsibleTrigger>
                  <CollapsibleContent className="mt-1 px-1 py-1.5">
                    <p className="whitespace-pre-wrap rounded-lg border-l-2 border-primary bg-muted p-3 font-mono text-xs leading-relaxed text-foreground/90">
                      {source.excerpt}
                    </p>
                    <div className="mt-2 flex items-center justify-between gap-2 text-[10px] text-muted-foreground font-mono">
                      <div className="flex gap-3">
                        {source.symbol_name && <span>sym: {source.symbol_name}</span>}
                        <span>chunk: {source.chunk_id.slice(0, 8)}</span>
                      </div>
                      {isCode && source.repo_id && source.file_path && (
                        <button
                          type="button"
                          onClick={() => {
                            const params = new URLSearchParams({
                              repo: source.repo_id!,
                              path: source.file_path!,
                            });
                            if (source.start_line) params.set("start", String(source.start_line));
                            if (source.end_line) params.set("end", String(source.end_line));
                            navigate(`/repositories?${params.toString()}`);
                          }}
                          className="inline-flex items-center gap-1 text-primary hover:underline"
                        >
                          Open in Explorer
                          <ExternalLink className="size-3" />
                        </button>
                      )}
                    </div>
                  </CollapsibleContent>
                </Collapsible>
              </motion.div>
            );
          })}
        </div>
      </ScrollArea>
    </div>
  );
}
