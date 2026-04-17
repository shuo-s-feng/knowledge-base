import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.scoring import note_scoring_fields
from apps.api.serializers import CreateArticleSerializer
from apps.jobs.models import IngestionJob
from apps.jobs.services.job_runner import (
    create_completed_job,
    fail_stale_job,
    find_active_article_mutation_job,
    start_job_in_background,
)
from django.db.models import Count

from apps.notes.models import Article
from apps.notes.services.article_snapshots import ensure_article_snapshot
from apps.notes.services.dedupe import (
    article_note_ids,
    build_ingest_result,
    normalized_article_lookup,
)
from apps.notes.services.filesystem import generate_article_id

logger = logging.getLogger("apps.api")


class ArticleListView(APIView):
    """GET /api/articles — List articles.
    POST /api/articles — Create article + trigger async processing.
    """

    def get(self, request):
        articles = Article.objects.all().order_by("-updated_at")
        results = [
            {
                "article_id": a.article_id,
                "title": a.title,
                "language": a.language,
                "status": a.status,
                "source_type": a.source_type,
                "source_uri": a.source_uri,
                "tags": a.tags,
                "note_count": a.notes.count(),
                "created_at": a.created_at.isoformat(),
                "updated_at": a.updated_at.isoformat(),
            }
            for a in articles
        ]
        return Response(results)

    def post(self, request):
        serializer = CreateArticleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        payload = {
            "text": data["text"],
            "title": data.get("title", ""),
            "source_uri": data.get("source_uri", ""),
            "source_type": data.get("source_type", "article"),
        }
        normalized, existing_article = normalized_article_lookup(
            payload["text"],
            source_uri=payload["source_uri"],
            source_type=payload["source_type"],
            title=payload["title"],
        )

        if existing_article is not None and existing_article.notes.exists():
            ensure_article_snapshot(existing_article)
            note_ids = article_note_ids(existing_article)
            result = build_ingest_result(
                article_id=existing_article.article_id,
                note_ids=note_ids,
                reused_note_ids=note_ids,
                deduplicated=True,
            )
            job = create_completed_job(job_type="create_article", payload=payload, result=result)
            return Response(
                {
                    "article_id": existing_article.article_id,
                    "job_id": str(job.job_id),
                    "status": job.status,
                    "deduplicated": True,
                    "note_ids": note_ids,
                },
                status=status.HTTP_202_ACCEPTED,
            )

        if existing_article is not None:
            article_id = existing_article.article_id
        else:
            article_id = generate_article_id()
            Article.objects.create(
                article_id=article_id,
                title=payload["title"] or normalized["title"],
                raw_text=payload["text"],
                content_hash=normalized["content_hash"],
                language=normalized["language"],
                source_type=payload["source_type"],
                source_uri=payload["source_uri"],
            )

        job = IngestionJob.objects.create(
            job_type="create_article",
            payload_json={**payload, "article_id": article_id},
        )

        start_job_in_background(str(job.job_id))

        return Response(
            {
                "article_id": article_id,
                "job_id": str(job.job_id),
                "status": job.status,
                "deduplicated": False,
            },
            status=status.HTTP_202_ACCEPTED,
        )


class ArticleDetailView(APIView):
    """GET/PUT/DELETE /api/articles/{article_id}"""

    def get(self, request, article_id):
        try:
            article = Article.objects.prefetch_related("notes").get(pk=article_id)
        except Article.DoesNotExist:
            return Response(
                {"error": f"Article {article_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        child_notes = article.notes.order_by("article_notes__created_at", "created_at")
        return Response({
            "article_id": article.article_id,
            "title": article.title,
            "raw_text": article.raw_text,
            "language": article.language,
            "status": article.status,
            "source_type": article.source_type,
            "source_uri": article.source_uri,
            "tags": article.tags,
            "note_count": child_notes.count(),
            "notes": [
                {
                    "note_id": n.note_id,
                    "title": n.title,
                    "status": n.status,
                    "needs_review": n.needs_review,
                    **note_scoring_fields(n),
                }
                for n in child_notes
            ],
            "created_at": article.created_at.isoformat(),
            "updated_at": article.updated_at.isoformat(),
        })

    def put(self, request, article_id):
        try:
            Article.objects.get(pk=article_id)
        except Article.DoesNotExist:
            return Response(
                {"error": f"Article {article_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        active_job = find_active_article_mutation_job(article_id)
        if active_job is not None:
            return _article_mutation_conflict(article_id, active_job)

        try:
            payload = {"article_id": article_id}
            for field in ("title", "raw_text", "tags", "source_type", "source_uri"):
                if field in request.data:
                    payload[field] = request.data.get(field)

            job = IngestionJob.objects.create(
                job_type="update_article",
                payload_json=payload,
            )
            start_job_in_background(str(job.job_id))
            return Response(
                {
                    "article_id": article_id,
                    "job_id": str(job.job_id),
                    "status": job.status,
                },
                status=status.HTTP_202_ACCEPTED,
            )
        except Exception as e:
            logger.error("Failed to update article %s: %s", article_id, e, exc_info=True)
            return Response(
                {"error": f"Update failed: {e}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def delete(self, request, article_id):
        try:
            Article.objects.get(pk=article_id)
        except Article.DoesNotExist:
            return Response(
                {"error": f"Article {article_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        active_job = find_active_article_mutation_job(article_id)
        if active_job is not None:
            return _article_mutation_conflict(article_id, active_job)

        try:
            job = IngestionJob.objects.create(
                job_type="delete_article",
                payload_json={"article_id": article_id},
            )
            start_job_in_background(str(job.job_id))
            return Response(
                {
                    "article_id": article_id,
                    "job_id": str(job.job_id),
                    "status": job.status,
                },
                status=status.HTTP_202_ACCEPTED,
            )
        except Exception as e:
            logger.error("Failed to delete article %s: %s", article_id, e, exc_info=True)
            return Response(
                {"error": f"Delete failed: {e}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ArticleActiveJobView(APIView):
    """GET /api/articles/{article_id}/active-job — Return the active job for an article, if any."""

    ACTIVE_JOB_TYPES = ("create_article", "update_article", "delete_article")
    ACTIVE_STATUSES = ("queued", "running")

    def get(self, request, article_id):
        job = (
            IngestionJob.objects.filter(
                job_type__in=self.ACTIVE_JOB_TYPES,
                status__in=self.ACTIVE_STATUSES,
                payload_json__article_id=article_id,
            )
            .order_by("-created_at")
            .first()
        )

        if job is None:
            return Response(status=status.HTTP_204_NO_CONTENT)

        if fail_stale_job(job):
            return Response(status=status.HTTP_204_NO_CONTENT)

        return Response({
            "job_id": str(job.job_id),
            "job_type": job.job_type,
            "status": job.status,
            "error": job.error,
            "result": job.result_json,
            "progress_pct": job.progress_pct,
            "progress_step": job.progress_step,
            "created_at": job.created_at.isoformat(),
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        })


def _article_mutation_conflict(article_id: str, job: IngestionJob) -> Response:
    return Response(
        {
            "error": "Article mutation already in progress",
            "conflict": {
                "entity_type": "article",
                "existing_id": article_id,
                "job_id": str(job.job_id),
            },
        },
        status=status.HTTP_409_CONFLICT,
    )
