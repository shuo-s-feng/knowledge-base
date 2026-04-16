from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from typing import Callable

from apps.retrieval.modes import RetrievalMode
from apps.api.scoring import note_scoring_fields
from apps.retrieval.services.credibility import apply_credibility_to_context
from apps.retrieval.services.decay import apply_decay_to_context, refresh_note_access
from apps.retrieval.services.semantic import RetrievalContext
from apps.retrieval.services.trace import QueryTrace

logger = logging.getLogger("apps.retrieval")


def _report(on_progress: Callable[[int, str], None] | None, pct: int, step: str) -> None:
    if on_progress:
        on_progress(pct, step)


@dataclass
class QueryResponse:
    query_id: str = ""
    mode_used: str = ""
    summary: str = ""
    answer: str = ""
    supporting_notes: list[dict] = field(default_factory=list)
    provenance: list[dict] = field(default_factory=list)
    conflicts: list[dict] = field(default_factory=list)
    image_results: list[dict] = field(default_factory=list)
    trace_steps: list[dict] = field(default_factory=list)
    latency_ms: int = 0


class QueryService:
    """Top-level orchestrator for the query path."""

    def __init__(
        self,
        semantic_retriever=None,
        graph_expander=None,
        planner=None,
        composer=None,
        fallback_retriever=None,
    ):
        self._semantic = semantic_retriever
        self._graph_expander = graph_expander
        self._planner = planner
        self._composer = composer
        self._fallback = fallback_retriever

    def answer_query(
        self,
        query: str,
        mode: str = "auto",
        top_k: int = 8,
        on_progress: Callable[[int, str], None] | None = None,
    ) -> QueryResponse:
        """Execute the full query pipeline."""
        start = time.time()
        trace = QueryTrace()

        # Route the query
        _report(on_progress, 5, "Routing query...")
        with trace.step("routing") as td:
            if mode == "auto" and self._planner:
                routing_result = self._planner.choose(query, requested_mode=mode)
            else:
                from apps.retrieval.services.planner import RoutingResult
                m = RetrievalMode(mode) if mode != "auto" else RetrievalMode.SEMANTIC
                routing_result = RoutingResult(mode=m, method="explicit", reason="User-specified mode")
            route = routing_result.mode
            td["mode"] = route.value
            td["method"] = routing_result.method
            td["reason"] = routing_result.reason
            td["matched_keywords"] = routing_result.matched_keywords

        # Retrieve context
        _report(on_progress, 15, "Searching knowledge base...")
        with trace.step("semantic_search") as td:
            context, search_meta = self._retrieve(query, route, top_k, on_progress=on_progress, trace=trace)
            td["hit_count"] = len(context.chunks)
            td["note_count"] = len(context.note_refs)
            td["top_scores"] = [round(c.score, 4) for c in context.chunks[:5]]
            td["retriever_used"] = search_meta["retriever_used"]
            td["semantic_available"] = search_meta["semantic_available"]
            if search_meta.get("fallback_reason"):
                td["fallback_reason"] = search_meta["fallback_reason"]

        # Score results
        _report(on_progress, 45, "Scoring results...")
        with trace.step("decay_scoring") as td:
            try:
                context, decay_mults = apply_decay_to_context(context)
                td["multipliers"] = {k: round(v, 4) for k, v in decay_mults.items()}
                td["notes_decayed"] = sum(1 for v in decay_mults.values() if v < 1.0)
            except Exception as e:
                logger.warning("Decay scoring failed, using raw scores: %s", e)
                td["error"] = str(e)

        with trace.step("credibility_scoring") as td:
            try:
                context, cred_mults = apply_credibility_to_context(context)
                td["multipliers"] = {k: round(v, 4) for k, v in cred_mults.items()}
            except Exception as e:
                logger.warning("Credibility scoring failed, using current scores: %s", e)
                td["error"] = str(e)

        # Load full note bodies for composition
        _enrich_note_bodies(context)

        # Compose answer
        _report(on_progress, 60, "Composing answer...")
        with trace.step("composition") as td:
            if self._composer:
                composed = self._composer.compose(query=query, context=context, search_meta=search_meta)
            else:
                composed = _fallback_compose(query, context, search_meta=search_meta)
            td["chunk_count"] = len(context.chunks)
            td["context_chars"] = sum(len(c.text) for c in context.chunks)

        _report(on_progress, 90, "Finalizing...")
        latency_ms = int((time.time() - start) * 1000)

        # Build supporting notes with scoring metadata, filtering out
        # notes that no longer exist in the database (e.g. deleted notes
        # whose chunks remain in Qdrant).
        note_ids_list = [ref.note_id for ref in context.note_refs]
        note_scoring = {}
        db_lookup_ok = False
        try:
            from apps.notes.models import NoteFile

            for n in NoteFile.objects.filter(note_id__in=note_ids_list):
                note_scoring[n.note_id] = note_scoring_fields(n)
            db_lookup_ok = True
        except Exception:
            pass

        # Build image results from context
        image_results = [
            {
                "image_id": img["image_id"],
                "url": img["url"],
                "caption": img.get("caption", ""),
                "score": img.get("score", 0),
            }
            for img in getattr(context, "images", [])
        ]

        # Log query
        response = QueryResponse(
            mode_used=route.value if isinstance(route, RetrievalMode) else route,
            summary=composed.get("summary", ""),
            answer=composed.get("answer", ""),
            image_results=image_results,
            supporting_notes=[
                {"note_id": ref.note_id, "title": ref.title, **note_scoring.get(ref.note_id, {})}
                for ref in context.note_refs
                if not db_lookup_ok or ref.note_id in note_scoring
            ],
            provenance=[
                {"note_id": c.note_id, "chunk_id": c.chunk_id}
                for c in context.chunks
            ],
            conflicts=composed.get("conflicts", []),
            trace_steps=trace.to_list(),
            latency_ms=latency_ms,
        )

        self._log_query(query, response)
        return response

    def _retrieve(
        self,
        query: str,
        route: RetrievalMode,
        top_k: int,
        on_progress: Callable[[int, str], None] | None = None,
        trace: QueryTrace | None = None,
    ) -> tuple[RetrievalContext, dict]:
        if route == RetrievalMode.SEMANTIC:
            return self._search_with_fallback(query, top_k)
        elif route == RetrievalMode.SEMANTIC_PLUS_GRAPH:
            seed, search_meta = self._search_with_fallback(query, top_k)
            if self._graph_expander:
                _report(on_progress, 35, "Expanding with graph...")
                try:
                    expansion = self._graph_expander.expand(query, seed)
                    if trace:
                        with trace.step("graph_expansion") as td:
                            td["seed_entities"] = expansion.entities_found
                            td["related_chunk_count"] = expansion.related_chunk_count
                            td["related_note_ids"] = expansion.related_note_ids
                    return expansion.context, search_meta
                except Exception as e:
                    logger.warning("Graph expansion failed, returning seed context: %s", e)
                    if trace:
                        with trace.step("graph_expansion") as td:
                            td["error"] = str(e)
            return seed, search_meta
        else:
            # Fallback to semantic for unimplemented modes
            return self._search_with_fallback(query, top_k)

    def _search_with_fallback(self, query: str, top_k: int) -> tuple[RetrievalContext, dict]:
        search_meta = {
            "retriever_used": "none",
            "semantic_available": self._semantic is not None,
            "fallback_reason": None,
        }

        if self._semantic is not None:
            try:
                ctx = self._semantic.search(query, top_k=top_k)
                search_meta["retriever_used"] = "semantic"
                return ctx, search_meta
            except Exception as e:
                logger.warning("Primary retrieval failed, using local fallback: %s", e)
                search_meta["fallback_reason"] = str(e)

        if self._fallback is not None:
            search_meta["retriever_used"] = "keyword_fallback"
            return self._fallback.search(query, top_k=top_k), search_meta

        return RetrievalContext(mode=RetrievalMode.SEMANTIC), search_meta

    def _log_query(self, query: str, response: QueryResponse):
        try:
            from apps.jobs.models import QueryLog

            log = QueryLog.objects.create(
                query_text=query,
                retrieval_mode=response.mode_used,
                latency_ms=response.latency_ms,
                result_count=len(response.provenance),
                answer=response.answer,
                summary=response.summary,
                supporting_notes=response.supporting_notes,
                provenance=response.provenance,
                conflicts=response.conflicts,
                trace_steps=response.trace_steps,
            )
            response.query_id = str(log.query_id)
            note_ids = [n["note_id"] for n in response.supporting_notes]
            if note_ids:
                refresh_note_access(note_ids)
        except Exception as e:
            logger.warning("Failed to log query: %s", e)


def _enrich_note_bodies(context: RetrievalContext) -> None:
    """Load full note bodies from filesystem into context.note_bodies."""
    from pathlib import Path

    from apps.notes.models import NoteFile
    from apps.notes.services.filesystem import load_note

    note_ids = [ref.note_id for ref in context.note_refs]
    if not note_ids:
        return
    try:
        for note in NoteFile.objects.filter(note_id__in=note_ids):
            try:
                path = Path(note.path)
                if path.exists():
                    _, body = load_note(path)
                    context.note_bodies[note.note_id] = body
            except Exception as e:
                logger.warning("Failed to load note body for %s: %s", note.note_id, e)
    except Exception as e:
        logger.warning("Failed to enrich note bodies: %s", e)


def _empty_result_message(search_meta: dict | None = None) -> str:
    """Build a descriptive message when no chunks are retrieved."""
    if not search_meta:
        return "No relevant chunks were retrieved for this query."
    retriever = search_meta.get("retriever_used", "none")
    if retriever == "keyword_fallback":
        reason = search_meta.get("fallback_reason") or "Qdrant was not available"
        return (
            f"No results found. Semantic search was unavailable ({reason}); "
            "fell back to keyword search, which has limited cross-lingual support."
        )
    if retriever == "semantic":
        return (
            "No results found via semantic search. "
            "The vector collection may be empty — try re-indexing your notes."
        )
    return "No results found. No retrieval backend is available."


def _fallback_compose(query: str, context: RetrievalContext, *, search_meta: dict | None = None) -> dict:
    """Simple composition without LLM — just concatenate retrieved notes."""
    if not context.chunks:
        return {
            "summary": "No relevant information found.",
            "answer": _empty_result_message(search_meta),
            "conflicts": [],
        }

    parts = []
    seen_notes = set()
    for ref in context.note_refs:
        if ref.note_id in seen_notes:
            continue
        seen_notes.add(ref.note_id)

        if ref.note_id in context.note_bodies:
            body = context.note_bodies[ref.note_id]
        else:
            note_chunks = [c for c in context.chunks if c.note_id == ref.note_id]
            body = "\n\n".join(c.text for c in note_chunks)

        parts.append(f"{body}\n— [{ref.note_id}]")

    answer = "\n\n---\n\n".join(parts)
    summary = f"Found {len(context.note_refs)} relevant notes."

    return {"summary": summary, "answer": answer, "conflicts": []}
