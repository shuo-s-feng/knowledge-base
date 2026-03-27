from django.contrib import admin

from apps.notes.models import ChunkRecord, NoteFile


@admin.register(NoteFile)
class NoteFileAdmin(admin.ModelAdmin):
    list_display = ("note_id", "title", "status", "language", "created_at", "indexed_at")
    list_filter = ("status", "language", "source_type")
    search_fields = ("note_id", "title", "path")
    readonly_fields = ("note_id", "created_at", "updated_at")


@admin.register(ChunkRecord)
class ChunkRecordAdmin(admin.ModelAdmin):
    list_display = ("chunk_id", "note", "chunk_index", "token_count", "embedding_model")
    list_filter = ("embedding_model",)
    search_fields = ("chunk_id", "note__note_id", "content")
