import logging
from pathlib import Path

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.notes.models import NoteFile
from apps.notes.services.filesystem import load_note

logger = logging.getLogger("apps.api")


class NoteListView(APIView):
    """GET /api/notes — Return all notes."""

    def get(self, request):
        notes = NoteFile.objects.all().order_by("-updated_at")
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
                "created_at": note.created_at.isoformat(),
                "updated_at": note.updated_at.isoformat(),
                "indexed_at": note.indexed_at.isoformat() if note.indexed_at else None,
            }
            for note in notes
        ]
        return Response(results)


class NoteDetailView(APIView):
    """GET /api/notes/{note_id} — Return note content and metadata."""

    def get(self, request, note_id):
        try:
            note = NoteFile.objects.get(pk=note_id)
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
            "created_at": note.created_at.isoformat(),
            "updated_at": note.updated_at.isoformat(),
            "indexed_at": note.indexed_at.isoformat() if note.indexed_at else None,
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
