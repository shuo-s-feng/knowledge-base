import logging

from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.jobs.models import IngestionJob

logger = logging.getLogger("apps.api")


class JobStatusView(APIView):
    """GET /api/jobs/{job_id} — Return background job status."""

    def get(self, request, job_id):
        try:
            job = IngestionJob.objects.get(pk=job_id)
        except IngestionJob.DoesNotExist:
            return Response(
                {"error": f"Job {job_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            {
                "job_id": str(job.job_id),
                "job_type": job.job_type,
                "status": job.status,
                "error": job.error,
                "result": job.result_json,
                "created_at": job.created_at.isoformat(),
                "progress_pct": job.progress_pct,
                "progress_step": job.progress_step,
                "started_at": job.started_at.isoformat() if job.started_at else None,
                "finished_at": job.finished_at.isoformat() if job.finished_at else None,
            }
        )


class ReindexView(APIView):
    """POST /api/reindex/{note_id} — Rebuild indexes for a note."""

    def post(self, request, note_id):
        from apps.notes.models import NoteFile

        try:
            NoteFile.objects.get(pk=note_id)
        except NoteFile.DoesNotExist:
            return Response(
                {"error": f"Note {note_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        job = IngestionJob.objects.create(
            job_type="reindex_note",
            payload_json={"note_id": note_id},
        )

        try:
            from apps.jobs.services.reindex_worker import run_reindex

            run_reindex(note_id)
            job.status = "completed"
            job.finished_at = timezone.now()
            job.save()
        except Exception as e:
            logger.error("Reindex failed: %s", e)
            job.status = "failed"
            job.error = str(e)
            job.finished_at = timezone.now()
            job.save()

        return Response(
            {"job_id": str(job.job_id), "status": job.status},
            status=status.HTTP_202_ACCEPTED,
        )
