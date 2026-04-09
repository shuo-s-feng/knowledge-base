from __future__ import annotations

import logging
from typing import Callable

logger = logging.getLogger("apps.jobs")


def execute_query_job(
    payload: dict,
    on_progress: Callable[[int, str], None] | None = None,
) -> dict:
    """Execute a query job and return the result dict."""
    from apps.retrieval.services.factory import build_query_service

    query = payload["query"]
    mode = payload.get("mode", "auto")
    top_k = payload.get("top_k", 8)

    query_service = build_query_service()
    response = query_service.answer_query(
        query=query,
        mode=mode,
        top_k=top_k,
        on_progress=on_progress,
    )

    return {
        "query_id": response.query_id,
        "mode_used": response.mode_used,
        "summary": response.summary,
        "answer": response.answer,
        "supporting_notes": response.supporting_notes,
        "provenance": response.provenance,
        "conflicts": response.conflicts,
        "image_results": response.image_results,
        "trace_steps": response.trace_steps,
        "latency_ms": response.latency_ms,
    }
