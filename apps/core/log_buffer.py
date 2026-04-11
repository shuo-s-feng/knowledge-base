from __future__ import annotations

import itertools
import logging
import threading
from collections import deque
from datetime import datetime, timezone


class RingBufferHandler(logging.Handler):
    """Log handler that stores recent entries in a bounded in-memory deque."""

    def __init__(self, capacity: int = 1000):
        super().__init__()
        self._buffer: deque[dict] = deque(maxlen=capacity)
        self._counter = itertools.count(1)
        self._lock = threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            entry = {
                "id": next(self._counter),
                "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": self.format(record),
            }
            with self._lock:
                self._buffer.append(entry)
        except Exception:
            self.handleError(record)

    def get_entries(
        self,
        after_cursor: int = 0,
        logger_name: str | None = None,
        min_level: int | None = None,
        limit: int = 200,
    ) -> tuple[list[dict], int]:
        """Return entries newer than after_cursor, with optional filters.

        Returns (entries, latest_cursor).
        """
        with self._lock:
            snapshot = list(self._buffer)

        filtered = []
        for entry in snapshot:
            if entry["id"] <= after_cursor:
                continue
            if logger_name and not entry["logger"].startswith(logger_name):
                continue
            if min_level is not None:
                entry_level = getattr(logging, entry["level"], 0)
                if entry_level < min_level:
                    continue
            filtered.append(entry)

        has_more = len(filtered) > limit
        entries = filtered[:limit]
        latest_cursor = entries[-1]["id"] if entries else after_cursor
        return entries, latest_cursor, has_more


_handler_instance: RingBufferHandler | None = None
_instance_lock = threading.Lock()


def get_buffer() -> RingBufferHandler:
    """Return the singleton RingBufferHandler instance.

    If Django's logging config hasn't created one yet, creates a default.
    """
    global _handler_instance
    if _handler_instance is not None:
        return _handler_instance

    with _instance_lock:
        if _handler_instance is not None:
            return _handler_instance
        # Try to find an existing handler from the logging config
        for handler in logging.getLogger("apps").handlers:
            if isinstance(handler, RingBufferHandler):
                _handler_instance = handler
                return _handler_instance
        # Fallback: create one (shouldn't happen if settings.py is correct)
        _handler_instance = RingBufferHandler()
        return _handler_instance
