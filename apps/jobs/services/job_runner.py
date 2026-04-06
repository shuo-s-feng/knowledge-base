from __future__ import annotations

import logging
import threading

from django.db import close_old_connections
from django.utils import timezone

from apps.core.errors import DuplicateContentError
from apps.jobs.models import IngestionJob

logger = logging.getLogger("apps.jobs")

ARTICLE_MUTATION_JOB_TYPES = ("update_article", "delete_article")
ACTIVE_JOB_STATUSES = ("queued", "running")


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
    threading.Thread(
        target=_run_job_in_background,
        args=(job_id,),
        daemon=True,
    ).start()


def run_job(job_id: str) -> dict:
    """Execute a queued job and persist its lifecycle."""
    job = IngestionJob.objects.get(pk=job_id)
    job.status = "running"
    job.started_at = timezone.now()
    job.error = ""
    job.progress_pct = 0
    job.progress_step = "Starting"
    job.save(update_fields=["status", "started_at", "error", "progress_pct", "progress_step"])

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
    return result


def find_active_article_mutation_job(article_id: str) -> IngestionJob | None:
    return (
        IngestionJob.objects.filter(
            job_type__in=ARTICLE_MUTATION_JOB_TYPES,
            status__in=ACTIVE_JOB_STATUSES,
            payload_json__article_id=article_id,
        )
        .order_by("-created_at")
        .first()
    )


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
