from pathlib import Path

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.core.config import get_kb_config
from apps.notes.models import ChunkRecord, NoteFile
from apps.notes.services.chunking import chunk_note
from apps.notes.services.dedupe import find_note_by_hash
from apps.notes.services.filesystem import load_note
from apps.notes.services.normalize import normalize_text


class Command(BaseCommand):
    help = "Index an existing canonical Markdown note"

    def add_arguments(self, parser):
        parser.add_argument("path", help="Path to the canonical note file")

    def handle(self, *args, **options):
        filepath = Path(options["path"])
        if not filepath.exists():
            self.stderr.write(self.style.ERROR(f"File not found: {filepath}"))
            return

        meta, body = load_note(filepath)
        note_id = meta.get("note_id")
        if not note_id:
            self.stderr.write(self.style.ERROR("Note has no note_id in frontmatter"))
            return

        normalized = normalize_text(
            body,
            source_uri=meta.get("source_uri", ""),
            source_type=meta.get("source_type", ""),
            title=meta.get("title", ""),
        )
        content_hash = normalized["content_hash"]
        canonical_note = find_note_by_hash(content_hash)
        if canonical_note is not None and canonical_note.note_id != note_id:
            if canonical_note.indexed_at is None:
                from apps.jobs.services.reindex_worker import run_reindex

                run_reindex(canonical_note.note_id)

            self.stdout.write(
                self.style.SUCCESS(
                    f"Reused canonical note {canonical_note.note_id}: {canonical_note.title}"
                )
            )
            return

        note_record, created = NoteFile.objects.update_or_create(
            note_id=note_id,
            defaults={
                "path": str(filepath),
                "content_hash": content_hash,
                "title": meta.get("title", ""),
                "language": meta.get("language", "en"),
                "status": meta.get("status", "active"),
                "source_type": meta.get("source_type", ""),
                "source_uri": meta.get("source_uri", ""),
                "tags": meta.get("tags", []),
            },
        )

        chunks = chunk_note(note_id, body, title=meta.get("title", ""))
        for chunk in chunks:
            ChunkRecord.objects.update_or_create(
                chunk_id=chunk.chunk_id,
                defaults={
                    "note": note_record,
                    "chunk_index": chunk.chunk_index,
                    "content": chunk.content,
                    "token_count": chunk.token_count,
                    "content_hash": chunk.content_hash,
                },
            )

        # Index vectors and graph
        config = get_kb_config()
        from apps.notes.services.indexing import index_note_graph, index_note_vectors

        index_note_vectors(note_id, note_record, chunks, config)
        index_note_graph(note_id, note_record, chunks, config)

        note_record.indexed_at = timezone.now()
        note_record.save()

        action = "Created" if created else "Updated"
        self.stdout.write(
            self.style.SUCCESS(
                f"{action} note {note_id}: {meta.get('title', '')} ({len(chunks)} chunks)"
            )
        )
