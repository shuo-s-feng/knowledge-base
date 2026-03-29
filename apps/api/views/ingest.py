import logging
import threading

from django.db import close_old_connections
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers import IngestFileSerializer, IngestRawSerializer
from apps.jobs.models import IngestionJob

logger = logging.getLogger("apps.api")


def _run_ingest_in_background(job_id: str) -> None:
    """Run ingestion in a background thread with proper DB connection handling."""
    try:
        close_old_connections()
        from apps.jobs.services.ingest_worker import run_ingest_job

        run_ingest_job(job_id)
    except Exception:
        logger.exception("Background ingestion failed for job %s", job_id)
    finally:
        close_old_connections()


class IngestRawView(APIView):
    """POST /api/ingest/raw — Ingest raw text."""

    def post(self, request):
        serializer = IngestRawSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        job = IngestionJob.objects.create(
            job_type="ingest_raw",
            payload_json=serializer.validated_data,
        )

        threading.Thread(
            target=_run_ingest_in_background,
            args=(str(job.job_id),),
            daemon=True,
        ).start()

        return Response(
            {"job_id": str(job.job_id), "status": job.status},
            status=status.HTTP_202_ACCEPTED,
        )


class IngestFileView(APIView):
    """POST /api/ingest/file — Ingest uploaded file."""

    def post(self, request):
        serializer = IngestFileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        uploaded = request.FILES["file"]
        text = uploaded.read().decode("utf-8")

        job = IngestionJob.objects.create(
            job_type="ingest_raw",
            payload_json={
                "text": text,
                "title": uploaded.name,
                "source_uri": serializer.validated_data.get("source_uri", ""),
                "source_type": serializer.validated_data.get("source_type", "article"),
            },
        )

        threading.Thread(
            target=_run_ingest_in_background,
            args=(str(job.job_id),),
            daemon=True,
        ).start()

        return Response(
            {"job_id": str(job.job_id), "status": job.status},
            status=status.HTTP_202_ACCEPTED,
        )
