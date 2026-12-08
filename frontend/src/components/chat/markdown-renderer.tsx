import { Children, cloneElement, isValidElement, useState, type ReactNode } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { PrismLight as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark, oneLight } from "react-syntax-highlighter/dist/esm/styles/prism";
import python from "react-syntax-highlighter/dist/esm/languages/prism/python";
import javascript from "react-syntax-highlighter/dist/esm/languages/prism/javascript";
import typescript from "react-syntax-highlighter/dist/esm/languages/prism/typescript";
import bash from "react-syntax-highlighter/dist/esm/languages/prism/bash";
import json from "react-syntax-highlighter/dist/esm/languages/prism/json";
import sql from "react-syntax-highlighter/dist/esm/languages/prism/sql";
import yaml from "react-syntax-highlighter/dist/esm/languages/prism/yaml";
import css from "react-syntax-highlighter/dist/esm/languages/prism/css";
import markdown from "react-syntax-highlighter/dist/esm/languages/prism/markdown";
import { Check, Copy } from "lucide-react";
import type { SourceInfo } from "@/api/types";
import { useSettings } from "@/hooks/use-settings";
import { cn } from "@/lib/utils";

SyntaxHighlighter.registerLanguage("python", python);
SyntaxHighlighter.registerLanguage("javascript", javascript);
SyntaxHighlighter.registerLanguage("typescript", typescript);
SyntaxHighlighter.registerLanguage("bash", bash);
SyntaxHighlighter.registerLanguage("shell", bash);
SyntaxHighlighter.registerLanguage("json", json);
SyntaxHighlighter.registerLanguage("sql", sql);
SyntaxHighlighter.registerLanguage("yaml", yaml);
SyntaxHighlighter.registerLanguage("css", css);
SyntaxHighlighter.registerLanguage("markdown", markdown);
SyntaxHighlighter.registerLanguage("md", markdown);
SyntaxHighlighter.registerLanguage("js", javascript);
SyntaxHighlighter.registerLanguage("ts", typescript);
SyntaxHighlighter.registerLanguage("py", python);
SyntaxHighlighter.registerLanguage("sh", bash);

function CodeCopyButton({ code }: { code: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      onClick={() => {
        navigator.clipboard.writeText(code);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }}
      className="flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
    >
      {copied ? (
        <>
          <Check className="size-3 text-emerald-500" />
          Copied
        </>
      ) : (
        <>
          <Copy className="size-3" />
          Copy
        </>
      )}
    </button>
  );
}

function matchCitationToken(
  token: string,
  sources: SourceInfo[]
): { index: number; source: SourceInfo } | null {
  const numMatch = /^\[\s*(\d{1,2})\s*\]$/.exec(token);
  if (numMatch) {
    const idx = Number(numMatch[1]) - 1;
    if (idx >= 0 && idx < sources.length) {
      return { index: idx, source: sources[idx] };
    }
    return null;
  }

  const inner = token.slice(1, -1).trim();
  if (!inner) return null;
  const targetLower = inner
    .split(/\s+/)[0]
    .split(":")[0]
    .toLowerCase();

  for (let i = 0; i < sources.length; i += 1) {
    const s = sources[i];
    const fname = (s.filename ?? "").toLowerCase();
    const fpath = (s.file_path ?? "").toLowerCase();
    const base = fpath.split("/").pop() ?? "";
    if (
      (fname && (fname === targetLower || fname.includes(targetLower))) ||
      (fpath && (fpath === targetLower || base === targetLower))
    ) {
      return { index: i, source: s };
    }
  }
  return null;
}

const CITATION_TOKEN_RE = /(\[[^[\]\n]{1,100}\])/g;

function renderWithCitations(
  node: ReactNode,
  sources: SourceInfo[] | undefined,
  onSelectCitation?: (index: number, source: SourceInfo) => void
): ReactNode {
  if (!sources?.length || !onSelectCitation) return node;
  if (typeof node === "string") {
    const parts = node.split(CITATION_TOKEN_RE);
    if (parts.length === 1) return node;
    return parts.map((part, idx) => {
      if (part.startsWith("[") && part.endsWith("]")) {
        const hit = matchCitationToken(part, sources);
        if (hit) {
          return (
            <button
              key={`cit-${idx}-${hit.index}`}
              type="button"
              onClick={() => onSelectCitation(hit.index, hit.source)}
              title={`Inspect source: ${hit.source.file_path ?? hit.source.filename ?? "Citation"}`}
              className="mx-0.5 inline-flex items-center rounded border border-primary/30 bg-primary/10 px-1.5 py-0.5 font-mono text-[11px] font-medium text-primary transition-colors hover:bg-primary/20"
            >
              {part}
            </button>
          );
        }
      }
      return part;
    });
  }
  if (Array.isArray(node)) {
    return Children.map(node, (child) => renderWithCitations(child, sources, onSelectCitation));
  }
  if (isValidElement<{ children?: ReactNode }>(node)) {
    if (node.type === "code" || node.type === "pre" || node.type === "button") {
      return node;
    }
    if (node.props.children) {
      return cloneElement(node, {
        ...node.props,
        children: renderWithCitations(node.props.children, sources, onSelectCitation),
      });
    }
  }
  return node;
}

export function MarkdownRenderer({
  content,
  sources,
  onSelectCitation,
}: {
  content: string;
  sources?: SourceInfo[];
  onSelectCitation?: (index: number, source: SourceInfo) => void;
}) {
  const { settings } = useSettings();
  const isDark = settings.theme === "dark";

  return (
    <div className="max-w-none text-sm leading-relaxed text-foreground">
      <Markdown
        remarkPlugins={[remarkGfm]}
        components={{
          h2: ({ children }) => (
            <h2 className="mb-2 mt-5 border-b border-border pb-1 text-base font-semibold text-foreground first:mt-0">
              {children}
            </h2>
          ),
          h3: ({ children }) => (
            <h3 className="mb-1.5 mt-4 text-sm font-semibold text-foreground first:mt-0">
              {children}
            </h3>
          ),
          h4: ({ children }) => (
            <h4 className="mb-1 mt-3 text-xs font-semibold uppercase tracking-wide text-muted-foreground first:mt-0">
              {children}
            </h4>
          ),
          p: ({ children }) => (
            <p className="my-2 first:mt-0 last:mb-0">
              {renderWithCitations(children, sources, onSelectCitation)}
            </p>
          ),
          strong: ({ children }) => (
            <strong className="font-semibold text-foreground">{children}</strong>
          ),
          em: ({ children }) => (
            <em className="italic text-muted-foreground">{children}</em>
          ),
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-primary underline decoration-primary/40 underline-offset-2 hover:decoration-primary"
            >
              {children}
            </a>
          ),
          ul: ({ children }) => (
            <ul className="my-2 list-disc space-y-0.5 pl-5 marker:text-muted-foreground">
              {children}
            </ul>
          ),
          ol: ({ children }) => (
            <ol className="my-2 list-decimal space-y-0.5 pl-5 marker:text-muted-foreground">
              {children}
            </ol>
          ),
          li: ({ children }) => (
            <li className="pl-0.5">
              {renderWithCitations(children, sources, onSelectCitation)}
            </li>
          ),
          blockquote: ({ children }) => (
            <blockquote className="my-3 rounded-r-lg border-l-2 border-primary bg-muted/60 py-2 pl-3 pr-3 text-sm text-muted-foreground [&>p]:my-1">
              {renderWithCitations(children, sources, onSelectCitation)}
            </blockquote>
          ),
          hr: () => <hr className="my-4 border-t border-border" />,
          del: ({ children }) => (
            <del className="text-muted-foreground line-through">{children}</del>
          ),
          table: ({ children }) => (
            <div className="my-3 overflow-x-auto rounded-lg border border-border">
              <table className="min-w-full text-left text-xs">
                {children}
              </table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="border-b border-border bg-muted/60 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              {children}
            </thead>
          ),
          tbody: ({ children }) => <tbody>{children}</tbody>,
          tr: ({ children }) => (
            <tr className="border-b border-border last:border-0">
              {children}
            </tr>
          ),
          th: ({ children }) => (
            <th className="px-3 py-2 font-semibold">{children}</th>
          ),
          td: ({ children }) => (
            <td className="px-3 py-2 text-foreground/90">{children}</td>
          ),
          input: ({ checked, ...props }) => (
            <input
              type="checkbox"
              checked={checked}
              disabled
              className="mr-1.5 rounded border-border text-primary"
              {...props}
            />
          ),
          code({ className, children, ...props }) {
            const match = /language-(\w+)/.exec(className || "");
            const codeString = String(children).replace(/\n$/, "");

            if (match) {
              return (
                <div className="group/code my-3 overflow-hidden rounded-lg border border-border">
                  <div className="flex items-center justify-between border-b border-border bg-muted/70 px-3 py-1.5">
                    <span className="font-mono text-[11px] font-medium text-muted-foreground">
                      {match[1]}
                    </span>
                    <CodeCopyButton code={codeString} />
                  </div>
                  <SyntaxHighlighter
                    style={isDark ? oneDark : oneLight}
                    language={match[1]}
                    PreTag="div"
                    customStyle={{
                      margin: 0,
                      padding: "0.75rem 1rem",
                      background: isDark ? "#111114" : "#fafafa",
                      fontSize: "12px",
                      lineHeight: "1.6",
                    }}
                  >
                    {codeString}
                  </SyntaxHighlighter>
                </div>
              );
            }

            return (
              <code
                className={cn(
                  "rounded border border-border bg-muted px-1.5 py-0.5 font-mono text-[0.85em] text-foreground",
                  className,
                )}
                {...props}
              >
                {children}
              </code>
            );
          },
          pre: ({ children }) => <>{children}</>,
        }}
      >
        {content}
      </Markdown>
    </div>
  );
}
