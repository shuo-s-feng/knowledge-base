"""Query inference trace collector.

Captures structured timing and data at each pipeline step during query execution.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field


@dataclass
class TraceStep:
    step: str
    started_at_ms: int
    duration_ms: int
    data: dict


class QueryTrace:
    """Lightweight collector that wraps pipeline phases with timing."""

    def __init__(self):
        self._t0 = time.monotonic()
        self._steps: list[TraceStep] = []

    @contextmanager
    def step(self, name: str):
        """Context manager that times a step. Yields a dict for the caller to populate."""
        data: dict = {}
        offset = int((time.monotonic() - self._t0) * 1000)
        start = time.monotonic()
        yield data
        duration = int((time.monotonic() - start) * 1000)
        self._steps.append(TraceStep(step=name, started_at_ms=offset, duration_ms=duration, data=data))

    def to_list(self) -> list[dict]:
        return [asdict(s) for s in self._steps]
