import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Link } from "react-router";
import {
  ArrowRight,
  Code2,
  Database,
  FileText,
  GitBranch,
  Layers,
  Lock,
  Search,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useSystemStatus } from "@/hooks/use-workspaces";
import { cn } from "@/lib/utils";

type DemoMode = "documents" | "codebase";

const PIPELINE_STEPS: Record<
  DemoMode,
  {
    title: string;
    subtitle: string;
    stages: { label: string; detail: string }[];
    sampleQuery: string;
    citationTag: string;
    answerSnippet: string;
  }
> = {
  documents: {
    title: "Multi-Format Document Provenance",
    subtitle: "PDF page spans, Markdown/HTML headings, and DOCX tables chunked cleanly into ChromaDB + BM25.",
    stages: [
      { label: "1. Parse", detail: "pypdf page_spans + section extraction" },
      { label: "2. Hybrid Search", detail: "Dense vectors + BM25 fused with RRF" },
      { label: "3. Grounded Cite", detail: "Exact filename + p.<page> reference" },
    ],
    sampleQuery: "How is database foreign-key enforcement configured?",
    citationTag: "[architecture.pdf p.12]",
    answerSnippet:
      "SQLite enables cascading deletes per connection using PRAGMA foreign_keys=ON before session commits.",
  },
  codebase: {
    title: "AST-Aware Codebase Intelligence",
    subtitle: "Python ast + offline compiled Tree-sitter grammars index complete functions, classes, and line spans.",
    stages: [
      { label: "1. AST Chunk", detail: "Python ast & Tree-sitter symbol extraction" },
      { label: "2. Diff Refresh", detail: "SHA-256 skip unchanged files on refresh" },
      { label: "3. Code Cite", detail: "Clickable file_path:L<start>-<end> jump" },
    ],
    sampleQuery: "Where are local Ollama URLs validated for offline safety?",
    citationTag: "[src/llm_handler/providers.py:L22-38]",
    answerSnippet:
      "validate_local_ollama_url() permits only loopback hosts (127.0.0.1, localhost, ::1) when offline mode is active.",
  },
};

export default function LandingPage() {
  const [demoMode, setDemoMode] = useState<DemoMode>("documents");
  const { data: systemStatus } = useSystemStatus();
  const activeDemo = PIPELINE_STEPS[demoMode];

  return (
    <div className="h-full overflow-auto p-6 md:p-10">
      <div className="mx-auto flex max-w-5xl flex-col gap-10">
        {/* Hero */}
        <motion.section
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.24, ease: "easeOut" }}
          className="flex flex-col gap-5 border-b border-border pb-8"
        >
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary" className="gap-1.5 font-mono text-xs">
              <ShieldCheck className="size-3.5 text-primary" />
              Offline-First Local Execution
            </Badge>
            {systemStatus && (
              <Badge variant={systemStatus.ollama_reachable ? "default" : "outline"} className="font-mono text-xs">
                {systemStatus.ollama_reachable
                  ? `Ollama Connected (${systemStatus.default_model})`
                  : "Local Ollama Standby"}
              </Badge>
            )}
          </div>

          <h1 className="max-w-3xl text-3xl font-semibold tracking-tight text-balance md:text-4xl">
            Cited answers across private documents and source repositories — zero cloud leakage.
          </h1>
          <p className="max-w-2xl text-base text-muted-foreground text-pretty">
            CiteVault combines local Ollama inference, hybrid BM25 + ChromaDB retrieval, and AST-aware code indexing into one workspace-isolated RAG workstation.
          </p>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <Link to="/chat">
              <Button size="default">
                Open Chat Workspace
                <ArrowRight className="ml-1.5 size-4" />
              </Button>
            </Link>
            <Link to="/overview">
              <Button variant="outline" size="default">
                Inspect Workspace Overview
              </Button>
            </Link>
          </div>
        </motion.section>

        {/* Interactive pipeline explainer */}
        <section className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold tracking-tight">How CiteVault Resolves Grounded Answers</h2>
              <p className="text-xs text-muted-foreground">
                Inspect document page tracking vs. polyglot AST symbol indexing.
              </p>
            </div>
            <div className="flex rounded-lg border border-border bg-muted p-1 text-xs">
              {(["documents", "codebase"] as const).map((mode) => {
                const selected = demoMode === mode;
                return (
                  <button
                    key={mode}
                    type="button"
                    onClick={() => setDemoMode(mode)}
                    className={cn(
                      "relative rounded-md px-3 py-1 font-medium capitalize transition-colors",
                      selected ? "text-foreground" : "text-muted-foreground hover:text-foreground"
                    )}
                  >
                    {selected && (
                      <motion.span
                        layoutId="landing-demo-pill"
                        transition={{ type: "spring", duration: 0.24, bounce: 0.15 }}
                        className="absolute inset-0 rounded-md bg-background shadow-xs"
                      />
                    )}
                    <span className="relative z-10">{mode === "documents" ? "Documents" : "Codebases"}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <AnimatePresence mode="wait">
            <motion.div
              key={demoMode}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.18, ease: "easeOut" }}
            >
              <Card>
                <CardHeader>
                  <div className="flex items-center gap-2">
                    {demoMode === "documents" ? (
                      <FileText className="size-4 text-primary" />
                    ) : (
                      <Code2 className="size-4 text-primary" />
                    )}
                    <CardTitle className="text-base">{activeDemo.title}</CardTitle>
                  </div>
                  <CardDescription>{activeDemo.subtitle}</CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-4">
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                    {activeDemo.stages.map((stage) => (
                      <div key={stage.label} className="rounded-lg border border-border bg-muted/40 p-3">
                        <div className="font-mono text-xs font-semibold text-foreground">{stage.label}</div>
                        <div className="mt-1 text-xs text-muted-foreground">{stage.detail}</div>
                      </div>
                    ))}
                  </div>

                  <div className="rounded-lg border border-border bg-card p-4 text-xs">
                    <div className="flex items-center gap-2 text-muted-foreground">
                      <Terminal className="size-3.5" />
                      <span className="font-mono">{activeDemo.sampleQuery}</span>
                    </div>
                    <p className="mt-2.5 text-sm text-foreground">{activeDemo.answerSnippet}</p>
                    <div className="mt-2.5">
                      <Badge variant="outline" className="font-mono text-[11px] text-primary">
                        {activeDemo.citationTag}
                      </Badge>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </motion.div>
          </AnimatePresence>
        </section>

        {/* Core architectural guarantees */}
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[
            {
              icon: Lock,
              title: "Strict Offline Guardrails",
              body: "Cloud LLM prefixes raise OfflinePolicyError when APP_OFFLINE_MODE=true; local loopback validation prevents accidental egress.",
            },
            {
              icon: Search,
              title: "Hybrid BM25 + RRF",
              body: "Reciprocal Rank Fusion combines dense embeddings and exact lexical matches, with intent routing for Docs, Code, or Auto.",
            },
            {
              icon: GitBranch,
              title: "Incremental Repo Indexing",
              body: "SHA-256 content hashes skip unmodified files on refresh while updating Python, JS/TS, Java, and C/C++ symbol spans.",
            },
            {
              icon: Layers,
              title: "Workspace Isolation",
              body: "Separate workspaces keep uploaded documents, cloned repositories, symbol tables, and vector filters strictly partitioned.",
            },
            {
              icon: Database,
              title: "Verifiable Citations",
              body: "Answer citations carry document page/section numbers or repository L<start>-<end> ranges that open directly in Code Explorer.",
            },
            {
              icon: ShieldCheck,
              title: "Keyboard-First Workflow",
              body: "Press Ctrl+K anywhere to switch workspaces, jump to repositories or conversations, or toggle light/dark themes.",
            },
          ].map((feat, idx) => {
            const Icon = feat.icon;
            return (
              <motion.div
                key={feat.title}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.18, delay: idx * 0.03, ease: "easeOut" }}
              >
                <Card className="h-full">
                  <CardHeader className="pb-2">
                    <CardTitle className="flex items-center gap-2 text-sm">
                      <Icon className="size-4 text-primary" />
                      {feat.title}
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="text-xs leading-relaxed text-muted-foreground">
                    {feat.body}
                  </CardContent>
                </Card>
              </motion.div>
            );
          })}
        </section>
      </div>
    </div>
  );
}
