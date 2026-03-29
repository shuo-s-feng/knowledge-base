import logging
import threading

from django.db import close_old_connections
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers import IngestArticleSerializer
from apps.core.errors import DuplicateContentError
from apps.jobs.models import IngestionJob
from apps.notes.models import Article
from apps.notes.services.article_lifecycle import delete_article, update_article
from apps.notes.services.dedupe import (
    article_note_ids,
    build_ingest_result,
    normalized_article_lookup,
)
from apps.notes.services.filesystem import generate_article_id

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


def _create_completed_ingest_job(payload: dict, result: dict) -> IngestionJob:
    now = timezone.now()
    return IngestionJob.objects.create(
        job_type="ingest_raw",
        status="completed",
        payload_json=payload,
        result_json=result,
        started_at=now,
        finished_at=now,
    )


class ArticleListView(APIView):
    """GET /api/articles — List articles.
    POST /api/articles — Create article + trigger async ingest.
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
        serializer = IngestArticleSerializer(data=request.data)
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
            note_ids = article_note_ids(existing_article)
            result = build_ingest_result(
                article_id=existing_article.article_id,
                note_ids=note_ids,
                reused_note_ids=note_ids,
                deduplicated=True,
            )
            job = _create_completed_ingest_job(payload, result)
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
            job_type="ingest_raw",
            payload_json={**payload, "article_id": article_id},
        )

        threading.Thread(
            target=_run_ingest_in_background,
            args=(str(job.job_id),),
            daemon=True,
        ).start()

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
                }
                for n in child_notes
            ],
            "created_at": article.created_at.isoformat(),
            "updated_at": article.updated_at.isoformat(),
        })

    def put(self, request, article_id):
        """Update article. If raw_text changes, re-ingest as background job (202).
        Otherwise metadata-only update (200).
        """
        try:
            data = request.data
            article, job_id = update_article(
                article_id,
                title=data.get("title"),
                raw_text=data.get("raw_text"),
                tags=data.get("tags"),
                source_type=data.get("source_type"),
                source_uri=data.get("source_uri"),
            )

            result = {
                "article_id": article.article_id,
                "title": article.title,
                "status": article.status,
                "tags": article.tags,
                "updated_at": article.updated_at.isoformat(),
            }

            if job_id:
                # Kick off background re-ingest
                threading.Thread(
                    target=_run_ingest_in_background,
                    args=(job_id,),
                    daemon=True,
                ).start()
                result["job_id"] = job_id
                return Response(result, status=status.HTTP_202_ACCEPTED)

            return Response(result)

        except Article.DoesNotExist:
            return Response(
                {"error": f"Article {article_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except DuplicateContentError as e:
            return Response(
                {
                    "error": str(e),
                    "conflict": {"entity_type": e.entity_type, "existing_id": e.existing_id},
                },
                status=status.HTTP_409_CONFLICT,
            )
        except Exception as e:
            logger.error("Failed to update article %s: %s", article_id, e, exc_info=True)
            return Response(
                {"error": f"Update failed: {e}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def delete(self, request, article_id):
        try:
            delete_article(article_id)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Article.DoesNotExist:
            return Response(
                {"error": f"Article {article_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            logger.error("Failed to delete article %s: %s", article_id, e, exc_info=True)
            return Response(
                {"error": f"Delete failed: {e}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
