from __future__ import annotations

import logging
from typing import Callable

logger = logging.getLogger("apps.jobs")

ProgressCallback = Callable[[int, str], None] | None


def make_job_progress_callback(job_id: str) -> Callable[[int, str], None]:
    """Return a callback that writes progress to the IngestionJob row.

    Uses ``filter().update()`` for a single atomic UPDATE with no SELECT.
    """

    def _update(pct: int, step: str) -> None:
        from apps.jobs.models import IngestionJob

        logger.info("[job %s] %d%% – %s", job_id[:8], pct, step)
        IngestionJob.objects.filter(pk=job_id).update(
            progress_pct=pct,
            progress_step=step,
        )

    return _update
