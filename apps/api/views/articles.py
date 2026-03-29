import logging
import threading

from django.db import close_old_connections
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers import IngestArticleSerializer
from apps.notes.models import Article, NoteFile
from apps.notes.services.article_lifecycle import delete_article, update_article
from apps.notes.services.filesystem import compute_content_hash, generate_article_id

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

        from apps.notes.services.normalize import normalize_text

        normalized = normalize_text(
            data["text"],
            source_uri=data.get("source_uri", ""),
            source_type=data.get("source_type", "article"),
            title=data.get("title", ""),
        )

        # Create article synchronously so the client gets the ID immediately
        article_id = generate_article_id()
        Article.objects.create(
            article_id=article_id,
            title=data.get("title") or normalized["title"],
            raw_text=data["text"],
            content_hash=compute_content_hash(data["text"]),
            language=normalized["language"],
            source_type=data.get("source_type", "article"),
            source_uri=data.get("source_uri", ""),
        )

        # Create background job with article_id in payload
        from apps.jobs.models import IngestionJob

        job = IngestionJob.objects.create(
            job_type="ingest_raw",
            payload_json={
                "text": data["text"],
                "title": data.get("title", ""),
                "source_uri": data.get("source_uri", ""),
                "source_type": data.get("source_type", "article"),
                "article_id": article_id,
            },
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
            },
            status=status.HTTP_202_ACCEPTED,
        )


class ArticleDetailView(APIView):
    """GET/PUT/DELETE /api/articles/{article_id}"""

    def get(self, request, article_id):
        try:
            article = Article.objects.get(pk=article_id)
        except Article.DoesNotExist:
            return Response(
                {"error": f"Article {article_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        child_notes = NoteFile.objects.filter(article=article).order_by("created_at")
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
