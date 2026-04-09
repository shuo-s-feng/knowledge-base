import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.jobs.models import QueryLog
from apps.notes.models import NoteFile

logger = logging.getLogger("apps.api")


def _filter_existing_notes(supporting_notes: list[dict] | None) -> list[dict]:
    """Remove references to notes that no longer exist in the database."""
    if not supporting_notes:
        return supporting_notes or []
    note_ids = [n["note_id"] for n in supporting_notes if "note_id" in n]
    existing_ids = set(
        NoteFile.objects.filter(note_id__in=note_ids).values_list("note_id", flat=True)
    )
    return [n for n in supporting_notes if n.get("note_id") in existing_ids]


def _serialize_query_log(log, *, include_trace: bool = False):
    data = {
        "query_id": str(log.query_id),
        "query_text": log.query_text,
        "retrieval_mode": log.retrieval_mode,
        "answer": log.answer,
        "summary": log.summary,
        "supporting_notes": _filter_existing_notes(log.supporting_notes),
        "provenance": log.provenance,
        "conflicts": log.conflicts,
        "latency_ms": log.latency_ms,
        "result_count": log.result_count,
        "top_k": log.top_k,
        "created_at": log.created_at.isoformat(),
    }
    if include_trace:
        data["trace_steps"] = log.trace_steps or []
    return data


class QueryResultListView(APIView):
    """GET /api/query-results — List all saved query results."""

    def get(self, request):
        logs = QueryLog.objects.all()
        return Response([_serialize_query_log(log) for log in logs])


class QueryResultDetailView(APIView):
    """GET/PUT/DELETE /api/query-results/{query_id}"""

    def get(self, request, query_id):
        try:
            log = QueryLog.objects.get(pk=query_id)
        except QueryLog.DoesNotExist:
            return Response(
                {"error": f"Query result {query_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(_serialize_query_log(log, include_trace=True))

    def put(self, request, query_id):
        try:
            log = QueryLog.objects.get(pk=query_id)
        except QueryLog.DoesNotExist:
            return Response(
                {"error": f"Query result {query_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        updatable_fields = ("answer", "summary", "supporting_notes", "provenance", "conflicts")
        for field in updatable_fields:
            if field in request.data:
                setattr(log, field, request.data[field])

        log.save()
        return Response(_serialize_query_log(log))

    def delete(self, request, query_id):
        try:
            log = QueryLog.objects.get(pk=query_id)
        except QueryLog.DoesNotExist:
            return Response(
                {"error": f"Query result {query_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        log.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
