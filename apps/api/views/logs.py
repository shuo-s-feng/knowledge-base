from __future__ import annotations

import logging

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.log_buffer import get_buffer

LEVEL_MAP = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}


class LogsView(APIView):
    """Serve recent log entries from the in-memory ring buffer."""

    def get(self, request):
        cursor = int(request.query_params.get("cursor", 0))
        logger_name = request.query_params.get("logger") or None
        level_str = (request.query_params.get("level") or "").upper()
        min_level = LEVEL_MAP.get(level_str)
        limit = min(int(request.query_params.get("limit", 200)), 500)

        buf = get_buffer()
        entries, latest_cursor, has_more = buf.get_entries(
            after_cursor=cursor,
            logger_name=logger_name,
            min_level=min_level,
            limit=limit,
        )

        return Response({
            "entries": entries,
            "cursor": latest_cursor,
            "has_more": has_more,
        })
