import logging

from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers import IngestFileSerializer, IngestRawSerializer
from apps.jobs.models import IngestionJob

logger = logging.getLogger("apps.api")


class IngestRawView(APIView):
    """POST /api/ingest/raw — Ingest raw text."""

    def post(self, request):
        serializer = IngestRawSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        job = IngestionJob.objects.create(
            job_type="ingest_raw",
            payload_json=serializer.validated_data,
        )

        # Run ingestion synchronously for MVP
        try:
            from apps.jobs.services.ingest_worker import run_ingest_job

            run_ingest_job(str(job.job_id))
        except Exception as e:
            logger.error("Ingestion failed: %s", e)
            job.status = "failed"
            job.error = str(e)
            job.finished_at = timezone.now()
            job.save()

        job.refresh_from_db()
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

        try:
            from apps.jobs.services.ingest_worker import run_ingest_job

            run_ingest_job(str(job.job_id))
        except Exception as e:
            logger.error("Ingestion failed: %s", e)
            job.status = "failed"
            job.error = str(e)
            job.finished_at = timezone.now()
            job.save()

        job.refresh_from_db()
        return Response(
            {"job_id": str(job.job_id), "status": job.status},
            status=status.HTTP_202_ACCEPTED,
        )
