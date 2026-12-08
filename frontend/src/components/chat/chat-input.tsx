import { useState } from "react";
import type { KeyboardEvent } from "react";
import { SendHorizontal, Square } from "lucide-react";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";

interface ChatInputProps {
  onSend: (message: string) => void;
  onStop?: () => void;
  disabled?: boolean;
  isStreaming?: boolean;
  prefill?: string;
}

export function ChatInput({
  onSend,
  onStop,
  disabled,
  isStreaming,
  prefill,
}: ChatInputProps) {
  const [value, setValue] = useState(prefill ?? "");

  function handleSend() {
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setValue("");
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  return (
    <div className="border-t border-border bg-background/95 px-4 py-3">
      <div className="mx-auto flex w-full max-w-3xl items-end gap-2 rounded-xl border border-border bg-card p-2 shadow-xs focus-within:border-primary/60">
        <Textarea
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask a question about your workspace documents or codebases..."
          disabled={disabled}
          className="min-h-9 max-h-36 flex-1 resize-none border-0 bg-transparent px-2 py-1.5 shadow-none focus-visible:ring-0"
          rows={1}
        />
        {isStreaming && onStop ? (
          <Button
            type="button"
            variant="destructive"
            size="icon"
            aria-label="Stop generating"
            title="Stop generating"
            onClick={onStop}
          >
            <Square className="size-3.5" />
          </Button>
        ) : (
          <Button
            type="button"
            size="icon"
            aria-label="Send message"
            disabled={disabled || !value.trim()}
            onClick={handleSend}
          >
            <SendHorizontal className="size-4" />
          </Button>
        )}
      </div>
    </div>
  );
}
