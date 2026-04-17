from __future__ import annotations

import atexit
import datetime
import logging
import threading

from django.db import close_old_connections
from django.utils import timezone

from apps.core.errors import DuplicateContentError
from apps.jobs.models import IngestionJob

logger = logging.getLogger("apps.jobs")

ARTICLE_MUTATION_JOB_TYPES = ("update_article", "delete_article")
ACTIVE_JOB_STATUSES = ("queued", "running")
STALE_JOB_THRESHOLD = datetime.timedelta(hours=1)

_active_threads_lock = threading.Lock()
_active_threads: set[threading.Thread] = set()


def wait_for_jobs(timeout: float | None = 300) -> None:
    """Wait for all active background job threads to finish."""
    with _active_threads_lock:
        threads = list(_active_threads)
    if not threads:
        return
    logger.info("Waiting for %d background job(s) to finish...", len(threads))
    for t in threads:
        t.join(timeout=timeout)
        if t.is_alive():
            logger.warning("Job thread %s did not finish within timeout", t.name)


atexit.register(wait_for_jobs)


def create_completed_job(*, job_type: str, payload: dict, result: dict) -> IngestionJob:
    now = timezone.now()
    return IngestionJob.objects.create(
        job_type=job_type,
        status="completed",
        payload_json=payload,
        result_json=result,
        started_at=now,
        finished_at=now,
    )


def start_job_in_background(job_id: str) -> None:
    t = threading.Thread(
        target=_run_job_in_background,
        args=(job_id,),
        daemon=False,
        name=f"job-{job_id}",
    )
    with _active_threads_lock:
        _active_threads.add(t)
    t.start()


def run_job(job_id: str) -> dict:
    """Execute a queued job and persist its lifecycle."""
    job = IngestionJob.objects.get(pk=job_id)
    job.status = "running"
    job.started_at = timezone.now()
    job.error = ""
    job.progress_pct = 0
    job.progress_step = "Starting"
    job.save(update_fields=["status", "started_at", "error", "progress_pct", "progress_step"])
    logger.info("Job %s (%s) started", job_id[:8], job.job_type)

    try:
        result = _dispatch_job(job)
    except DuplicateContentError as exc:
        logger.error("Job %s failed: %s", job_id, exc, exc_info=True)
        job.status = "failed"
        job.error = str(exc)
        job.result_json = {
            "article_id": job.payload_json.get("article_id"),
            "conflict": {
                "entity_type": exc.entity_type,
                "existing_id": exc.existing_id,
            },
        }
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "error", "result_json", "finished_at"])
        raise
    except Exception as exc:
        logger.error("Job %s failed: %s", job_id, exc, exc_info=True)
        job.status = "failed"
        job.error = str(exc)
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "error", "finished_at"])
        raise

    job.status = "completed"
    job.result_json = result
    job.progress_pct = 100
    job.progress_step = "Complete"
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "result_json", "progress_pct", "progress_step", "finished_at"])
    logger.info("Job %s (%s) completed", job_id[:8], job.job_type)
    return result


def fail_stale_job(job: IngestionJob) -> bool:
    """Mark a job as failed if it has been running/queued for too long.

    Returns True if the job was stale and has been marked failed.
    """
    started = job.started_at or job.created_at
    if timezone.now() - started < STALE_JOB_THRESHOLD:
        return False
    job.status = "failed"
    job.error = "Job timed out (stale — no progress for over 1 hour)"
    job.finished_at = timezone.now()
    job.save(update_fields=["status", "error", "finished_at"])
    logger.warning("Marked stale job %s (%s) as failed", str(job.job_id)[:8], job.job_type)
    return True


def find_active_article_mutation_job(article_id: str) -> IngestionJob | None:
    job = (
        IngestionJob.objects.filter(
            job_type__in=ARTICLE_MUTATION_JOB_TYPES,
            status__in=ACTIVE_JOB_STATUSES,
            payload_json__article_id=article_id,
        )
        .order_by("-created_at")
        .first()
    )
    if job is not None and fail_stale_job(job):
        return None
    return job


def _dispatch_job(job: IngestionJob) -> dict:
    from apps.jobs.services.progress import make_job_progress_callback

    on_progress = make_job_progress_callback(str(job.job_id))

    if job.job_type in ("create_article", "ingest_raw"):
        from apps.jobs.services.article_worker import execute_create_article_job

        return execute_create_article_job(job.payload_json, on_progress=on_progress)

    if job.job_type == "update_article":
        from apps.jobs.services.article_worker import execute_update_article_job

        return execute_update_article_job(job.payload_json, on_progress=on_progress)

    if job.job_type == "delete_article":
        from apps.jobs.services.article_worker import execute_delete_article_job

        return execute_delete_article_job(job.payload_json, on_progress=on_progress)

    if job.job_type == "query":
        from apps.jobs.services.query_worker import execute_query_job

        return execute_query_job(job.payload_json, on_progress=on_progress)

    raise ValueError(f"Unsupported job type: {job.job_type}")


def _run_job_in_background(job_id: str) -> None:
    try:
        close_old_connections()
        run_job(job_id)
    except Exception:
        logger.exception("Background job failed for job %s", job_id)
    finally:
        close_old_connections()
        with _active_threads_lock:
            _active_threads.discard(threading.current_thread())
