import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { useDocumentChunks } from "@/hooks/use-documents";

interface ChunkViewerProps {
  docId: string;
}

export function ChunkViewer({ docId }: ChunkViewerProps) {
  const [showFull, setShowFull] = useState(false);
  const { data, isLoading } = useDocumentChunks(docId, showFull);
  const [filter, setFilter] = useState("");

  if (isLoading) {
    return (
      <div className="flex flex-col gap-2 p-4">
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-3/4" />
        <Skeleton className="h-4 w-1/2" />
      </div>
    );
  }

  const chunks = data?.chunks ?? [];
  const filtered = filter
    ? chunks.filter((c) => {
        const text = (c.content ?? c.excerpt).toLowerCase();
        return text.includes(filter.toLowerCase());
      })
    : chunks;

  return (
    <div className="flex flex-col gap-3 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Input
          placeholder="Filter chunks..."
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="max-w-xs"
        />
        <Button
          type="button"
          variant={showFull ? "default" : "outline"}
          size="xs"
          onClick={() => setShowFull((prev) => !prev)}
        >
          {showFull ? "Showing Full Chunks" : "Show Full Chunks"}
        </Button>
      </div>
      <ScrollArea className="max-h-72">
        <div className="flex flex-col gap-2">
          {filtered.map((chunk) => {
            const page = chunk.metadata?.page_number;
            const section = chunk.metadata?.section;
            const text = showFull && chunk.content ? chunk.content : chunk.excerpt;
            return (
              <div
                key={chunk.chunk_id}
                className="rounded-lg border-l-2 border-primary/40 bg-muted/50 p-3 text-xs leading-relaxed text-muted-foreground"
              >
                {(page != null || typeof section === "string") && (
                  <div className="mb-1.5 flex flex-wrap gap-1.5">
                    {page != null && (
                      <Badge variant="outline" className="font-mono text-[10px]">
                        p.{String(page)}
                      </Badge>
                    )}
                    {typeof section === "string" && section && (
                      <Badge variant="secondary" className="text-[10px]">
                        {section}
                      </Badge>
                    )}
                  </div>
                )}
                <div className="whitespace-pre-wrap text-foreground/90">{text}</div>
              </div>
            );
          })}
          {filtered.length === 0 && (
            <p className="py-4 text-center text-xs text-muted-foreground">
              No chunks found.
            </p>
          )}
        </div>
      </ScrollArea>
    </div>
  );
}
