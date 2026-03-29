from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers import IngestFileSerializer, IngestRawSerializer
from apps.jobs.models import IngestionJob
from apps.jobs.services.job_runner import create_completed_job, start_job_in_background
from apps.notes.services.dedupe import (
    article_note_ids,
    build_ingest_result,
    normalized_article_lookup,
)


class IngestRawView(APIView):
    """POST /api/ingest/raw — Ingest raw text."""

    def post(self, request):
        serializer = IngestRawSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = serializer.validated_data

        _, existing_article = normalized_article_lookup(
            payload["text"],
            title=payload.get("title", ""),
            source_uri=payload.get("source_uri", ""),
            source_type=payload.get("source_type", "article"),
        )
        if existing_article is not None and existing_article.notes.exists():
            note_ids = article_note_ids(existing_article)
            result = build_ingest_result(
                article_id=existing_article.article_id,
                note_ids=note_ids,
                reused_note_ids=note_ids,
                deduplicated=True,
            )
            job = create_completed_job(job_type="ingest_raw", payload=payload, result=result)
            return Response(
                {
                    "job_id": str(job.job_id),
                    "status": job.status,
                    "deduplicated": True,
                    "article_id": existing_article.article_id,
                    "note_ids": note_ids,
                },
                status=status.HTTP_202_ACCEPTED,
            )

        job = IngestionJob.objects.create(
            job_type="ingest_raw",
            payload_json=payload,
        )

        start_job_in_background(str(job.job_id))

        return Response(
            {"job_id": str(job.job_id), "status": job.status, "deduplicated": False},
            status=status.HTTP_202_ACCEPTED,
        )


class IngestFileView(APIView):
    """POST /api/ingest/file — Ingest uploaded file."""

    def post(self, request):
        serializer = IngestFileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        uploaded = request.FILES["file"]
        text = uploaded.read().decode("utf-8")
        payload = {
            "text": text,
            "title": uploaded.name,
            "source_uri": serializer.validated_data.get("source_uri", ""),
            "source_type": serializer.validated_data.get("source_type", "article"),
        }

        _, existing_article = normalized_article_lookup(
            payload["text"],
            title=payload["title"],
            source_uri=payload["source_uri"],
            source_type=payload["source_type"],
        )
        if existing_article is not None and existing_article.notes.exists():
            note_ids = article_note_ids(existing_article)
            result = build_ingest_result(
                article_id=existing_article.article_id,
                note_ids=note_ids,
                reused_note_ids=note_ids,
                deduplicated=True,
            )
            job = create_completed_job(job_type="ingest_raw", payload=payload, result=result)
            return Response(
                {
                    "job_id": str(job.job_id),
                    "status": job.status,
                    "deduplicated": True,
                    "article_id": existing_article.article_id,
                    "note_ids": note_ids,
                },
                status=status.HTTP_202_ACCEPTED,
            )

        job = IngestionJob.objects.create(
            job_type="ingest_raw",
            payload_json=payload,
        )

        start_job_in_background(str(job.job_id))

        return Response(
            {"job_id": str(job.job_id), "status": job.status, "deduplicated": False},
            status=status.HTTP_202_ACCEPTED,
        )
