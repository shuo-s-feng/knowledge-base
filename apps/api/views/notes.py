import logging
from pathlib import Path

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.scoring import note_scoring_fields
from apps.core.errors import DuplicateContentError
from apps.notes.models import NoteFile
from apps.notes.services.filesystem import load_note
from apps.notes.services.lifecycle import delete_note, update_note

logger = logging.getLogger("apps.api")


class NoteListView(APIView):
    """GET /api/notes — Return all notes."""

    def get(self, request):
        notes = NoteFile.objects.prefetch_related("articles").all().order_by("-updated_at")
        results = [
            {
                "note_id": note.note_id,
                "title": note.title,
                "path": note.path,
                "language": note.language,
                "status": note.status,
                "source_type": note.source_type,
                "source_uri": note.source_uri,
                "tags": note.tags,
                "article_count": note.articles.count(),
                "article_ids": list(
                    note.articles.order_by("article_notes__created_at", "article_id").values_list(
                        "article_id",
                        flat=True,
                    )
                ),
                "created_at": note.created_at.isoformat(),
                "updated_at": note.updated_at.isoformat(),
                "indexed_at": note.indexed_at.isoformat() if note.indexed_at else None,
                "last_accessed_at": note.last_accessed_at.isoformat() if note.last_accessed_at else None,
                "access_count": note.access_count,
                "needs_review": note.needs_review,
                **note_scoring_fields(note),
            }
            for note in notes
        ]
        return Response(results)


class NoteDetailView(APIView):
    """GET /api/notes/{note_id} — Return note content and metadata."""

    def get(self, request, note_id):
        try:
            note = NoteFile.objects.prefetch_related("articles").get(pk=note_id)
        except NoteFile.DoesNotExist:
            return Response(
                {"error": f"Note {note_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        result = {
            "note_id": note.note_id,
            "title": note.title,
            "path": note.path,
            "language": note.language,
            "status": note.status,
            "source_type": note.source_type,
            "source_uri": note.source_uri,
            "tags": note.tags,
            "article_count": note.articles.count(),
            "article_ids": list(
                note.articles.order_by("article_notes__created_at", "article_id").values_list(
                    "article_id",
                    flat=True,
                )
            ),
            "created_at": note.created_at.isoformat(),
            "updated_at": note.updated_at.isoformat(),
            "indexed_at": note.indexed_at.isoformat() if note.indexed_at else None,
            "last_accessed_at": note.last_accessed_at.isoformat() if note.last_accessed_at else None,
            "access_count": note.access_count,
            "needs_review": note.needs_review,
            **note_scoring_fields(note),
        }

        # Try to load full content
        try:
            path = Path(note.path)
            if path.exists():
                meta, body = load_note(path)
                result["body"] = body
        except Exception as e:
            logger.warning("Could not load note body: %s", e)

        return Response(result)

    def put(self, request, note_id):
        """PUT /api/notes/{note_id} — Update note content and/or metadata.

        Cascades changes to filesystem, Qdrant vectors, and Neo4j graph.
        """
        try:
            data = request.data
            updated = update_note(
                note_id,
                title=data.get("title"),
                body=data.get("body"),
                tags=data.get("tags"),
                status=data.get("status"),
                source_type=data.get("source_type"),
                source_uri=data.get("source_uri"),
            )
            return Response({
                "note_id": updated.note_id,
                "title": updated.title,
                "status": updated.status,
                "tags": updated.tags,
                "updated_at": updated.updated_at.isoformat(),
            })
        except NoteFile.DoesNotExist:
            return Response(
                {"error": f"Note {note_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except FileNotFoundError as e:
            return Response(
                {"error": str(e)},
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
            logger.error("Failed to update note %s: %s", note_id, e, exc_info=True)
            return Response(
                {"error": f"Update failed: {e}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def delete(self, request, note_id):
        """DELETE /api/notes/{note_id} — Delete note and all associated data.

        Removes from filesystem, Django ORM, Qdrant vectors, and Neo4j graph.
        """
        try:
            delete_note(note_id)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except NoteFile.DoesNotExist:
            return Response(
                {"error": f"Note {note_id} not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as e:
            logger.error("Failed to delete note %s: %s", note_id, e, exc_info=True)
            return Response(
                {"error": f"Delete failed: {e}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
