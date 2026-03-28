from __future__ import annotations

import re
from collections import Counter

from apps.notes.models import ChunkRecord
from apps.retrieval.modes import RetrievalMode
from apps.retrieval.services.semantic import NoteReference, RetrievalContext
from apps.vector.services.search import SearchResult

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


class LocalKeywordRetriever:
    """Simple SQLite-backed retriever for local demo and fallback use."""

    def search(self, query: str, top_k: int = 8) -> RetrievalContext:
        query_text = query.strip()
        if not query_text:
            return RetrievalContext(mode=RetrievalMode.SEMANTIC)

        query_terms = _tokenize(query_text)
        chunks = (
            ChunkRecord.objects.select_related("note")
            .filter(note__status="active")
            .order_by("note_id", "chunk_index")
        )

        scored_hits: list[SearchResult] = []
        for chunk in chunks.iterator():
            score = _score_chunk(query_text, query_terms, chunk.note.title, chunk.content)
            if score <= 0:
                continue

            scored_hits.append(
                SearchResult(
                    chunk_id=chunk.chunk_id,
                    note_id=chunk.note.note_id,
                    score=score,
                    text=chunk.content,
                    payload={
                        "title": chunk.note.title,
                        "path": chunk.note.path,
                        "status": chunk.note.status,
                        "source_type": chunk.note.source_type,
                    },
                )
            )

        scored_hits.sort(key=lambda hit: (-hit.score, hit.note_id, hit.chunk_id))
        top_hits = scored_hits[:top_k]

        return RetrievalContext(
            chunks=top_hits,
            note_refs=_build_note_refs(top_hits),
            mode=RetrievalMode.SEMANTIC,
        )


def _score_chunk(query: str, query_terms: list[str], title: str, content: str) -> float:
    title_lower = title.lower()
    content_lower = content.lower()
    combined = f"{title_lower}\n{content_lower}"
    score = 0.0

    query_lower = query.lower()
    if query_lower in title_lower:
        score += 6.0
    elif query_lower in combined:
        score += 4.0

    if not query_terms:
        return score

    content_terms = Counter(_tokenize(content_lower))
    title_terms = Counter(_tokenize(title_lower))

    matched_terms = 0
    for term in query_terms:
        term_score = 0.0

        if title_terms[term]:
            term_score += 3.0

        if content_terms[term]:
            term_score += 1.5 + min(content_terms[term] - 1, 2) * 0.5

        if term_score > 0:
            matched_terms += 1
            score += term_score

    if matched_terms:
        score += matched_terms / max(len(query_terms), 1)

    return score


def _build_note_refs(chunks: list[SearchResult]) -> list[NoteReference]:
    notes: dict[str, NoteReference] = {}
    for chunk in chunks:
        existing = notes.get(chunk.note_id)
        if existing is None or chunk.score > existing.score:
            notes[chunk.note_id] = NoteReference(
                note_id=chunk.note_id,
                title=chunk.payload.get("title", ""),
                path=chunk.payload.get("path", ""),
                score=chunk.score,
            )

    return sorted(notes.values(), key=lambda note: note.score, reverse=True)


def _tokenize(text: str) -> list[str]:
    return [token.lower() for token in _TOKEN_RE.findall(text) if len(token) > 1]
