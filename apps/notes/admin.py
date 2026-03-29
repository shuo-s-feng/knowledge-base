from django.contrib import admin

from apps.notes.models import Article, ArticleNote, ChunkRecord, NoteFile


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("article_id", "title", "status", "language", "created_at", "updated_at")
    list_filter = ("status", "language", "source_type")
    search_fields = ("article_id", "title", "source_uri")
    readonly_fields = ("article_id", "created_at", "updated_at")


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


@admin.register(ArticleNote)
class ArticleNoteAdmin(admin.ModelAdmin):
    list_display = ("article", "note", "created_at")
    search_fields = ("article__article_id", "note__note_id")
    readonly_fields = ("created_at",)
