import logging

from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.jobs.models import IngestionJob

logger = logging.getLogger("apps.api")


class JobListView(APIView):
    """GET /api/jobs — List all background jobs, most recent first."""

    def get(self, request):
        limit = int(request.query_params.get("limit", 50))
        status_filter = request.query_params.get("status")
        job_type_filter = request.query_params.get("job_type")

        qs = IngestionJob.objects.all()
        if status_filter:
            qs = qs.filter(status=status_filter)
        if job_type_filter:
            qs = qs.filter(job_type__in=job_type_filter.split(","))
        jobs = qs[:limit]

        return Response([
            {
                "job_id": str(j.job_id),
                "job_type": j.job_type,
                "status": j.status,
                "error": j.error,
                "payload": j.payload_json,
                "result": j.result_json,
                "progress_pct": j.progress_pct,
                "progress_step": j.progress_step,
                "created_at": j.created_at.isoformat(),
                "started_at": j.started_at.isoformat() if j.started_at else None,
                "finished_at": j.finished_at.isoformat() if j.finished_at else None,
            }
            for j in jobs
        ])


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
