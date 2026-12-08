"""
Unified RAG backend — stateful facade that wires ChromaDB + SQLite persistence.

RAG Pipeline Position:
  INDEXING:  File -> DocumentLoader -> TextChunker -> ChromaDB (auto-embed + store)
                                                   -> SQLite (DocumentRecord metadata)

  QUERYING:  Question -> ChromaDB (auto-embed query, cosine search) -> top-K chunks
                      -> LLMHandler (build context, generate answer) -> Response

  CHAT:      Conversation -> Messages -> sliding window -> LLM (multi-turn context)
             All persisted in SQLite via SQLModel.

What concept it teaches:
  The Facade pattern — RAGBackend is a single entry point that coordinates four
  independent subsystems (document loading, vector storage, relational persistence,
  LLM generation) so that callers never need to know how they interact.

Why this approach over alternatives:
  The old backend created in-memory data structures that were lost on restart.
  This rewrite persists documents in ChromaDB (vectors) and SQLite (metadata +
  conversations), so data survives process restarts. The constructor accepts
  pre-built engine and collection objects (dependency injection) so tests can
  pass ephemeral/in-memory instances.

Where it fits in the RAG pipeline:
  This is the ORCHESTRATION layer. It does not implement any algorithm itself —
  it delegates to DocumentLoader (parsing), TextChunker (splitting),
  ChromaVectorStore (embedding + search), and LLMHandler (generation).
"""

import inspect
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session

from .api.schemas.telemetry import StageTelemetry
from .config import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    DEFAULT_MODEL,
    EVAL_MODEL,
    REASONING_MODEL,
    RERANK_OVER_FETCH_N,
    RETRIEVER_STRATEGY,
    SLIDING_WINDOW_SIZE,
    TOP_K_RESULTS,
    WORKSPACES_DIR,
    is_offline_mode,
    ollama_base_url,
    strict_local_llm,
)
from .conversations import ConversationHistory, ConversationStore
from .domain import SearchResult
from .evaluation import MessageEvaluator
from .ingestion import DocumentLoader, TextChunker
from .llm_handler import LLMHandler
from .models.repository import RepositoryRecord
from .models.workspace import DEFAULT_WORKSPACE_ID
from .query_engine import QueryEngine, StreamResult
from .query_engine.citation_validator import validate_answer_citations
from .retrieval import build_retrieval_plan, route_query_scope
from .services import DocumentService, RepositoryService, WorkspaceService
from .vector_store import ChromaVectorStore

logger = logging.getLogger(__name__)


def _source_dict(result: SearchResult) -> dict[str, Any]:
    """Shape one retrieved chunk into the source-citation dict the API returns.

    This is the single definition of a source citation. Both query paths use it,
    so a citation carries the same fields whichever endpoint produced it.

    Args:
        result: One chunk returned by the Retriever.

    Returns:
        The citation dict the API serialises and the frontend renders.

    BEFORE: the synchronous path spread this dict and added ``chunk_index``;
            the streaming path used the dict as-is, so the two endpoints
            returned different field sets for the same concept.
    AFTER:  ``chunk_index`` lives here, so the shapes cannot drift again.
    WHY:    one component renders citations from both paths.
    """
    return {
        "doc_id": result.doc_id,
        "chunk_id": result.chunk_id,
        "filename": result.metadata.get("filename"),
        "score": round(result.score, 4),
        "excerpt": result.content[:300],
        "chunk_index": result.metadata.get("chunk_index"),
        "workspace_id": result.metadata.get("workspace_id", DEFAULT_WORKSPACE_ID),
        "source_kind": result.metadata.get("source_kind", "document"),
        "page_number": result.metadata.get("page_number"),
        "section": result.metadata.get("section"),
        "file_path": result.metadata.get("file_path"),
        "repo_id": result.metadata.get("repo_id"),
        "symbol_name": result.metadata.get("symbol_name"),
        "start_line": result.metadata.get("start_line"),
        "end_line": result.metadata.get("end_line"),
    }


# One event streamed out of RAGBackend.stream_query: a label plus either a
# display string (status/reasoning/token) or a payload dict (done/telemetry).
# WHY named here and not reused from query_engine: the engine's terminal event
#      carries a StreamResult, which this facade consumes rather than forwards.
#      The two shapes are deliberately different, so they get different names.
BackendStreamEvent = tuple[str, "str | dict"]


class RAGBackend:
    """Stateful RAG facade that persists data across requests and restarts.

    Coordinates two data stores:
      - ChromaDB: chunk text + embeddings (vector search)
      - SQLite: document metadata, conversations, messages, sources

    Lifecycle:
      1. ingest_file() / ingest_bytes() — parse, chunk, embed, persist
      2. query() / stream_query() — retrieve, generate, optionally persist chat
      3. delete_document() — remove from both stores
      4. Conversation CRUD — create, list, get, update, delete, search, export, share

    PATTERN: Dependency injection — the constructor takes a pre-built SQLAlchemy
    engine and ChromaDB collection so tests can supply ephemeral instances while
    production code supplies persistent ones.
    """

    def __init__(
        self,
        engine: Engine,
        collection: Any,
        workspaces_dir: Path | None = None,
    ) -> None:
        self._workspaces_dir = workspaces_dir or WORKSPACES_DIR
        self.engine = engine

        # WHY: ChromaVectorStore is a thin wrapper that provides a clean API
        #      (upsert, query, delete_by_doc_id, get_stats) over the raw
        #      ChromaDB collection.
        self.vector_store = ChromaVectorStore(collection=collection)

        self.loader = DocumentLoader()

        # TRADE-OFF: Recursive chunking gives better retrieval quality than
        #            fixed-size because it respects paragraph/sentence boundaries.
        # SINGLE SOURCE: chunk size/overlap come from config (CHUNK_SIZE/
        #            CHUNK_OVERLAP) so the eval harness benchmarks production's
        #            actual chunking, not a drifted copy (issue #16, step 4c).
        self.chunker = TextChunker(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
            strategy="recursive",
        )

        offline = is_offline_mode()
        allow_dummy = not strict_local_llm()
        base_url = ollama_base_url()

        # WHY: DEFAULT_MODEL from config ensures the UI and backend share the
        #      same fallback model without hard-coding the name.
        self.llm = LLMHandler(
            model=DEFAULT_MODEL,
            ollama_base_url=base_url,
            offline_mode=offline,
            allow_dummy_fallback=allow_dummy,
        )

        self.reasoning_llm = LLMHandler(
            model=REASONING_MODEL,
            max_tokens=2048,
            ollama_base_url=base_url,
            offline_mode=offline,
            allow_dummy_fallback=True,
        )

        self.eval_llm = LLMHandler(
            model=EVAL_MODEL,
            max_tokens=4096,
            ollama_base_url=base_url,
            offline_mode=offline,
            allow_dummy_fallback=True,
        )

        # PATTERN: Conversation persistence is its own module, depending only
        #          on the session factory. The facade keeps its public methods
        #          so routes are unaffected, but conversation bugs and their
        #          tests now concentrate in one place.
        self.conversations = ConversationStore(session_factory=self._session)
        self.history = ConversationHistory(session_factory=self._session)

        # PATTERN: The evaluation cluster is its own module. The facade keeps
        #          the three public methods so routes are unaffected, but the
        #          skip/dedup decisions and their tests now live in one place.
        self.evaluator = MessageEvaluator(session_factory=self._session, judge_llm=self.eval_llm)

        # PATTERN: The QueryEngine owns retrieve->generate for both the sync and
        #          streaming paths. The Retriever is selected from config
        #          (RETRIEVER_STRATEGY) behind the seam, so a validated eval
        #          chain is promoted to production by configuration, not a
        #          rewrite. Default "dense" preserves current behaviour.
        # WHY the plan carries top_k: reranking changes how many chunks the
        #      engine ends up with, so the count is part of the composition
        #      rather than a constant the caller supplies alongside it. This
        #      rule used to exist only on the eval side.
        # WHY the answer handler is passed in: the multi_query strategy expands
        #      the user's query with an LLM call, and the facade already owns a
        #      configured handler. Every other strategy ignores the argument.
        plan = build_retrieval_plan(
            RETRIEVER_STRATEGY,
            self.vector_store,
            top_k=TOP_K_RESULTS,
            rerank_over_fetch_n=RERANK_OVER_FETCH_N,
            llm=self.llm,
        )
        self.query_engine = QueryEngine(
            retriever=plan.retriever,
            llm=self.llm,
            reasoning_llm=self.reasoning_llm,
            top_k=plan.top_k,
        )

        # Focused domain services keep this facade thin without breaking existing callers.
        self.workspace_service = WorkspaceService(
            session_factory=self._session,
            vector_store=self.vector_store,
        )
        self.document_service = DocumentService(
            session_factory=self._session,
            vector_store=self.vector_store,
            loader=self.loader,
            chunker=self.chunker,
            workspaces_dir=self._workspaces_dir,
        )
        self.repository_service = RepositoryService(
            session_factory=self._session,
            vector_store=self.vector_store,
            workspaces_dir=self._workspaces_dir,
        )

        logger.info(
            "RAGBackend initialised (engine=%s, answer_model=%s, reasoning_model=%s, "
            "eval_model=%s, retriever=%s)",
            engine.url,
            DEFAULT_MODEL,
            REASONING_MODEL,
            EVAL_MODEL,
            RETRIEVER_STRATEGY,
        )

    # ------------------------------------------------------------------ #
    # Session helper                                                       #
    # ------------------------------------------------------------------ #

    def _session(self) -> Session:
        """Create a new SQLModel session bound to the backend's engine.

        Returns:
            A Session instance. Use as a context manager:
                with self._session() as session:
                    session.add(obj)
                    session.commit()

        WHY: Each operation gets its own short-lived session rather than
        sharing one across the backend's lifetime. This prevents stale reads,
        thread-safety issues, and keeps transaction scope tight.
        """
        return Session(self.engine)

    # ------------------------------------------------------------------ #
    # Document ingestion                                                   #
    # ------------------------------------------------------------------ #

    def ingest_file(
        self,
        file_path: str | Path,
        original_filename: str | None = None,
        workspace_id: str = DEFAULT_WORKSPACE_ID,
        *,
        chunker: TextChunker | None = None,
        persist_copy: bool = True,
    ) -> dict[str, Any]:
        """Load a file from disk, chunk it, and persist to both stores."""
        return self.document_service.ingest_file(
            file_path,
            original_filename=original_filename,
            workspace_id=workspace_id,
            chunker=chunker,
            persist_copy=persist_copy,
        )

    def ingest_bytes(
        self,
        filename: str,
        data: bytes,
        workspace_id: str = DEFAULT_WORKSPACE_ID,
    ) -> dict[str, Any]:
        """Ingest raw file bytes (e.g. from an upload endpoint)."""
        return self.document_service.ingest_bytes(filename, data, workspace_id=workspace_id)

    # ------------------------------------------------------------------ #
    # Querying                                                             #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _scope_where(
        workspace_id: str | None = DEFAULT_WORKSPACE_ID,
        source_mode: str = "all",
    ) -> dict[str, Any] | None:
        """Build a Chroma/BM25 metadata scope filter from workspace and source mode."""
        where: dict[str, Any] = {}
        if workspace_id:
            where["workspace_id"] = workspace_id
        if source_mode in ("document", "repository"):
            where["source_kind"] = source_mode
        return where or None

    def query(
        self,
        question: str,
        top_k: int | None = None,
        model: str | None = None,
        workspace_id: str = DEFAULT_WORKSPACE_ID,
        source_mode: str = "all",
    ) -> dict[str, Any]:
        """Run a full RAG query: retrieve chunks -> build context -> generate answer."""
        result, _ = self.query_with_telemetry(
            question,
            top_k=top_k,
            model=model,
            workspace_id=workspace_id,
            source_mode=source_mode,
        )
        return result

    def query_with_telemetry(
        self,
        question: str,
        top_k: int | None = None,
        model: str | None = None,
        workspace_id: str = DEFAULT_WORKSPACE_ID,
        source_mode: str = "all",
    ) -> tuple[dict[str, Any], StageTelemetry]:
        """Run a full RAG query and return per-stage observability data."""
        effective_mode = route_query_scope(question, source_mode)
        where = self._scope_where(workspace_id=workspace_id, source_mode=effective_mode)
        if where is not None and "where" in inspect.signature(self.query_engine.ask).parameters:
            results, answer, telemetry = self.query_engine.ask(
                question,
                top_k=top_k,
                model=model,
                where=where,
            )
        else:
            results, answer, telemetry = self.query_engine.ask(
                question,
                top_k=top_k,
                model=model,
            )

        sources = [_source_dict(r) for r in results]

        # PATTERN: Confidence = clamped average of the three best similarity
        #          scores; 0.0 when there are no results (empty index or a
        #          refusal).
        # BUG FIX: this read ``results[:3]`` — the first three *positions*, not
        #          the three best *scores*. The two are the same list only while
        #          the retriever returns results in descending-score order.
        #          Dense, reranked and multi-query retrieval do; hybrid
        #          retrieval does not — it orders by fused RRF rank, and a
        #          BM25-only hit carries score 0.0 because no cosine similarity
        #          exists for it. With the default top_k of 5, a hybrid answer
        #          led by two sparse-only hits reported roughly a third of its
        #          real confidence — [0.0, 0.0, 0.88, 0.85, 0.80] scored 0.293
        #          instead of 0.843, because the slice kept the two zeroes and
        #          discarded the two strongest chunks. The frontend renders
        #          that number to the user. (At three results or fewer the two
        #          forms agree, which is why this survived the first pass.)
        # WHY sort rather than require ordering at the seam: ``retrieve``
        #          promises descending *relevance*, not descending *score* —
        #          each strategy scores in its own space, and hybrid's is not
        #          monotone in rank. The same conflation is what
        #          ``RefusalHandler.should_refuse`` had to shed (ADR 0009).
        #          Asking for the best scores is the question this metric means.
        top_scores = sorted((r.score for r in results), reverse=True)[:3]
        confidence = (
            round(max(0.0, min(1.0, sum(top_scores) / len(top_scores))), 4) if top_scores else 0.0
        )

        return (
            {
                "answer": answer,
                "sources": sources,
                "confidence": confidence,
                "citation_validation": validate_answer_citations(answer, results),
            },
            telemetry,
        )

    def stream_query(
        self,
        question: str,
        top_k: int | None = None,
        model: str | None = None,
        conversation_id: str | None = None,
        workspace_id: str = DEFAULT_WORKSPACE_ID,
        source_mode: str = "all",
    ) -> Iterator[BackendStreamEvent]:
        """Retrieve context and stream reasoning + answer with chain-of-thought events.

        Event stream shape (in order):
          ("status", str)         — programmatic retrieval milestones
          ("reasoning", str)      — LLM chain-of-thought tokens (brief pre-answer pass)
          ("token", str)          — final answer tokens
          ("done", dict)          — sources + persistence metadata  [UNCHANGED SHAPE]
          ("telemetry", dict)     — StageTelemetry dict (NEW — additive, after done)

        WHY telemetry is last: Old consumers that handle status/reasoning/token/done
        and ignore unknown event types continue to work. The ("telemetry", ...) event
        is purely additive — no existing event shape is modified.

        WHY two LLM calls: The reasoning pass uses a focused prompt that asks
        the model to think out loud about the retrieved context BEFORE giving
        an answer. This makes the agent's reasoning visible to users (like
        ChatGPT's "thinking" mode) at the cost of a short extra call.

        WHY only the answer is persisted: Reasoning is ephemeral scaffolding
        for UX, not a durable artifact of the conversation. Persisting it
        would double storage and confuse the sliding-window context.

        WHY telemetry covers the answer pass only (not reasoning):
        The reasoning pass uses a separate model (REASONING_MODEL) with its own
        cost. Telemetry here tracks the user-visible answer generation; the
        engine drops the reasoning pass's usage so the "per-query cost" display
        reflects one model's spend.

        WHY persistence is deferred to the terminal event: the QueryEngine owns
        retrieve->generate and yields a terminal ("result", ...) carrying the
        chunks + telemetry. This facade owns only conversation persistence — it
        saves the user and assistant messages together, and only when retrieval
        produced results, so an empty index leaves nothing persisted (as before)
        and all conversation writes concentrate at one point.

        Yields:
            Tuples as described above.
        """
        # The sliding window is prior *completed* pairs; the current question is
        # unpaired, so computing the window before persisting the user message is
        # behaviour-identical to computing it after (the old ordering).
        history = self._get_sliding_window(conversation_id) if conversation_id else []
        effective_mode = route_query_scope(question, source_mode)
        where = self._scope_where(workspace_id=workspace_id, source_mode=effective_mode)

        answer_parts: list[str] = []
        result: StreamResult | None = None
        stream_iter = (
            self.query_engine.ask_stream(
                question, top_k=top_k, model=model, history=history, where=where
            )
            if where is not None
            and "where" in inspect.signature(self.query_engine.ask_stream).parameters
            else self.query_engine.ask_stream(
                question, top_k=top_k, model=model, history=history
            )
        )
        for event_type, data in stream_iter:
            if isinstance(data, StreamResult):
                result = data  # internal terminal event — consumed, not forwarded
                continue
            if event_type == "token":
                answer_parts.append(data)
            yield (event_type, data)

        # The engine always emits exactly one terminal StreamResult (both the
        # normal and the no-results/refusal paths), so this binds every time.
        assert result is not None, "QueryEngine.ask_stream emitted no terminal result"
        results = result.results
        sources = [_source_dict(r) for r in results]

        if conversation_id and results:
            self._save_message(conversation_id, "user", question)
            assistant_msg_id = self._save_message(
                conversation_id,
                "assistant",
                "".join(answer_parts),
                model=result.model,
                sources=sources,
            )
            # WHY: Auto-title on the first turn so the sidebar shows something
            #      meaningful; message_id + conversation_id let the frontend
            #      update local state without re-fetching.
            self._auto_title(conversation_id, question)
            yield (
                "done",
                {
                    "sources": sources,
                    "message_id": assistant_msg_id,
                    "conversation_id": conversation_id,
                },
            )
        else:
            yield ("done", {"sources": sources})

        # Telemetry last (additive): the done event is what the client waits on
        # for sources; telemetry is a secondary signal.
        yield ("telemetry", result.telemetry.model_dump())

    # ------------------------------------------------------------------ #
    # Document management                                                  #
    # ------------------------------------------------------------------ #

    def delete_document(self, doc_id: str) -> int:
        """Remove a document from both ChromaDB and SQLite."""
        return self.document_service.delete_document(doc_id)

    def reindex_document(
        self,
        doc_id: str,
        *,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        strategy: str | None = None,
    ) -> dict[str, Any] | None:
        """Re-parse and re-chunk a previously stored document, replacing stale vectors."""
        return self.document_service.reindex_document(
            doc_id,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            strategy=strategy,
        )

    def list_documents(self, workspace_id: str | None = None) -> list[dict[str, Any]]:
        """Return metadata for ingested documents, optionally scoped to a workspace."""
        return self.document_service.list_documents(workspace_id=workspace_id)

    # ------------------------------------------------------------------ #
    # Workspaces — delegated to WorkspaceService                           #
    # ------------------------------------------------------------------ #

    def list_workspaces(self) -> list[dict[str, Any]]:
        """Return all configured workspaces."""
        return self.workspace_service.list_workspaces()

    def create_workspace(self, name: str, description: str = "") -> dict[str, Any]:
        """Create a new isolated workspace."""
        return self.workspace_service.create_workspace(name, description=description)

    def delete_workspace(self, workspace_id: str) -> bool:
        """Delete a non-default workspace and purge all owned documents, repos, and vectors."""
        return self.workspace_service.delete_workspace(workspace_id)

    # ------------------------------------------------------------------ #
    # Repositories — delegated to RepositoryService                        #
    # ------------------------------------------------------------------ #

    def ingest_repository(
        self,
        *,
        source_type: str,
        source: str,
        workspace_id: str = DEFAULT_WORKSPACE_ID,
        name: str | None = None,
        github_token: str | None = None,
    ) -> dict[str, Any]:
        """Acquire (GitHub clone or read-only local directory) and index a codebase."""
        return self.repository_service.ingest_repository(
            source_type=source_type,
            source=source,
            workspace_id=workspace_id,
            name=name,
            github_token=github_token,
        )

    def refresh_repository(
        self,
        repo_id: str,
        *,
        github_token: str | None = None,
    ) -> dict[str, Any] | None:
        """Incrementally re-index a registered repository (pulling if GitHub)."""
        return self.repository_service.refresh_repository(repo_id, github_token=github_token)

    def list_repositories(self, workspace_id: str | None = None) -> list[dict[str, Any]]:
        """Return registered repositories, optionally filtered by workspace."""
        return self.repository_service.list_repositories(workspace_id=workspace_id)

    def get_repository_files(self, repo_id: str) -> list[dict[str, Any]] | None:
        """Return indexed files for a repository."""
        return self.repository_service.get_repository_files(repo_id)

    def get_repository_file_content(self, repo_id: str, rel_path: str) -> dict[str, Any] | None:
        """Safely read an indexed source file inside the repository for Code Explorer."""
        return self.repository_service.get_repository_file_content(repo_id, rel_path)

    def get_repository_symbols(
        self,
        repo_id: str,
        query: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]] | None:
        """Return extracted AST symbols for a repository, optionally filtered by name."""
        return self.repository_service.get_repository_symbols(repo_id, query=query, limit=limit)

    def get_repository_dependencies(
        self,
        repo_id: str,
        file_path: str | None = None,
    ) -> list[dict[str, Any]] | None:
        """Return cross-file import/dependency edges for a repository."""
        return self.repository_service.get_repository_dependencies(repo_id, file_path=file_path)

    def get_repository_stats(self, repo_id: str) -> dict[str, Any] | None:
        """Return language, parser, file, symbol, and chunk breakdowns for a repository."""
        return self.repository_service.get_repository_stats(repo_id)

    def start_repository_job(
        self,
        *,
        job_type: str,
        workspace_id: str,
        work_fn: Any,
        target_id: str = "",
    ) -> dict[str, Any]:
        """Execute a repository indexing operation asynchronously and track status in SQLite."""
        return self.repository_service.start_repository_job(
            job_type=job_type,
            workspace_id=workspace_id,
            work_fn=work_fn,
            target_id=target_id,
        )

    def get_index_job(self, job_id: str) -> dict[str, Any] | None:
        """Fetch status and result payload for a background indexing job."""
        return self.repository_service.get_index_job(job_id)

    def delete_repository(self, repo_id: str) -> int | None:
        """Remove a repository's chunks, records, and managed clone (never local user folders)."""
        return self.repository_service.delete_repository(repo_id)

    @staticmethod
    def _repo_summary_dict(
        repo: RepositoryRecord,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Shape repository metadata without exposing raw local filesystem paths."""
        return RepositoryService.repo_summary_dict(repo, extra=extra)

    def get_document_chunks(self, doc_id: str) -> list[dict[str, Any]]:
        """Return all chunks for a specific document from ChromaDB."""
        return self.document_service.get_document_chunks(doc_id)

    def get_stats(self) -> dict[str, Any]:
        """Return combined statistics from both stores."""
        return self.document_service.get_stats()

    # ------------------------------------------------------------------ #
    # Conversation CRUD — delegated to ConversationStore                   #
    # ------------------------------------------------------------------ #

    def create_conversation(self, title: str = "New Chat") -> dict[str, Any]:
        """Create a conversation.

        Args:
            title: Human-readable title.

        Returns:
            The conversation summary.
        """
        return self.conversations.create(title)

    def list_conversations(self) -> list[dict[str, Any]]:
        """Return every conversation in sidebar order (pinned first).

        Returns:
            Conversation summaries.
        """
        return self.conversations.list_all()

    def get_conversation(self, conversation_id: str) -> dict[str, Any] | None:
        """Return a conversation with its messages and their sources.

        Args:
            conversation_id: UUID of the conversation.

        Returns:
            The detail shape, or None when not found.
        """
        return self.conversations.get(conversation_id)

    def update_conversation(
        self,
        conversation_id: str,
        title: str | None = None,
        pinned: bool | None = None,
    ) -> dict[str, Any] | None:
        """Change a conversation's title and/or pinned state.

        Args:
            conversation_id: UUID of the conversation.
            title: New title, when supplied.
            pinned: New pinned state, when supplied.

        Returns:
            The updated summary, or None when not found.
        """
        return self.conversations.update(conversation_id, title=title, pinned=pinned)

    def delete_conversation(self, conversation_id: str) -> bool:
        """Delete a conversation with its messages and sources.

        Args:
            conversation_id: UUID of the conversation.

        Returns:
            True when deleted, False when not found.
        """
        return self.conversations.delete(conversation_id)

    def search_conversations(self, query: str) -> list[dict[str, Any]]:
        """Find conversations by title or message content.

        Args:
            query: Search string.

        Returns:
            Matching conversation summaries.
        """
        return self.conversations.search(query)

    def export_conversation(self, conversation_id: str) -> str | None:
        """Render a conversation as Markdown.

        Args:
            conversation_id: UUID of the conversation.

        Returns:
            A Markdown transcript, or None when not found.
        """
        return self.conversations.export_markdown(conversation_id)

    def create_share_token(self, conversation_id: str) -> str | None:
        """Mint a read-only share token for a conversation.

        Args:
            conversation_id: UUID of the conversation.

        Returns:
            The token, or None when not found.
        """
        return self.conversations.create_share_token(conversation_id)

    def get_shared_conversation(self, token: str) -> dict[str, Any] | None:
        """Return the conversation a share token points at.

        Args:
            token: The share token.

        Returns:
            The detail shape, or None when the token matches nothing.
        """
        return self.conversations.get_by_share_token(token)

    # ------------------------------------------------------------------ #
    # Evaluation                                                          #
    # ------------------------------------------------------------------ #

    def evaluate_faithfulness_realtime(
        self,
        message_id: str,
        answer: str,
        contexts: list[str],
    ) -> dict:
        """Score a freshly-generated answer for faithfulness and persist it.

        Args:
            message_id: UUID of the assistant Message to attach the score to.
            answer: The full generated answer text.
            contexts: Retrieved excerpts the answer should be grounded in.

        Returns:
            Dict with metric, score and reasoning; a zero-score sentinel on
            failure so callers can always read ``["score"]``.
        """
        return self.evaluator.score_realtime(message_id, answer, contexts)

    def evaluate_message(self, message_id: str) -> list[dict]:
        """Run every not-yet-recorded evaluation metric for a persisted message.

        Args:
            message_id: UUID of the assistant Message to evaluate.

        Returns:
            One dict per metric; empty when the message is not found.
        """
        return self.evaluator.score_message(message_id)

    def get_evaluation(self, message_id: str) -> list[dict]:
        """Return all stored evaluation scores for a message, calling no judge.

        Args:
            message_id: UUID of the assistant Message.

        Returns:
            One dict per stored metric; empty when nothing has been scored.
        """
        return self.evaluator.scores_for(message_id)

    # ------------------------------------------------------------------ #
    # Internal helpers — delegated to ConversationHistory                   #
    # ------------------------------------------------------------------ #

    def _save_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        model: str | None = None,
        sources: list[dict[str, Any]] | None = None,
    ) -> str:
        """Persist one message and its sources. See ConversationHistory."""
        return self.history.save_message(
            conversation_id, role, content, model=model, sources=sources
        )

    def _get_sliding_window(
        self,
        conversation_id: str,
        max_pairs: int = SLIDING_WINDOW_SIZE,
    ) -> list[dict[str, str]]:
        """Return the last N completed exchanges. See ConversationHistory."""
        return self.history.sliding_window(conversation_id, max_pairs=max_pairs)

    def _auto_title(self, conversation_id: str, first_query: str) -> None:
        """Name an untitled thread after its first question. See ConversationHistory."""
        self.history.auto_title(conversation_id, first_query)
