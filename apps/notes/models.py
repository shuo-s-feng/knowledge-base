from django.db import models

STATUS_CHOICES = [
    ("active", "Active"),
    ("superseded", "Superseded"),
    ("draft", "Draft"),
    ("archived", "Archived"),
]


class Article(models.Model):
    article_id = models.CharField(max_length=64, primary_key=True)
    title = models.CharField(max_length=512)
    raw_text = models.TextField()
    article_path = models.CharField(max_length=512, null=True, blank=True)
    content_hash = models.CharField(max_length=64, db_index=True)
    language = models.CharField(max_length=10, default="en")
    source_type = models.CharField(max_length=50, blank=True, default="")
    source_uri = models.CharField(max_length=1024, blank=True, default="")
    tags = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    notes = models.ManyToManyField(
        "NoteFile",
        through="ArticleNote",
        related_name="articles",
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.article_id}: {self.title}"


class NoteFile(models.Model):
    STATUS_CHOICES = STATUS_CHOICES

    note_id = models.CharField(max_length=64, primary_key=True)
    path = models.CharField(max_length=512, unique=True)
    content_hash = models.CharField(max_length=64, db_index=True)
    title = models.CharField(max_length=512)
    language = models.CharField(max_length=10, default="en")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    source_type = models.CharField(max_length=50, blank=True, default="")
    source_uri = models.CharField(max_length=1024, blank=True, default="")
    tags = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    indexed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.note_id}: {self.title}"


class ArticleNote(models.Model):
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="article_notes")
    note = models.ForeignKey(NoteFile, on_delete=models.CASCADE, related_name="article_notes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "article_id", "note_id"]
        unique_together = [("article", "note")]

    def __str__(self):
        return f"{self.article_id} -> {self.note_id}"


class ChunkRecord(models.Model):
    chunk_id = models.CharField(max_length=128, primary_key=True)
    note = models.ForeignKey(NoteFile, on_delete=models.CASCADE, related_name="chunks")
    chunk_index = models.IntegerField()
    content = models.TextField()
    token_count = models.IntegerField()
    embedding_model = models.CharField(max_length=128, blank=True, default="")
    embedding_dim = models.IntegerField(default=0)
    content_hash = models.CharField(max_length=64)

    class Meta:
        ordering = ["note", "chunk_index"]
        unique_together = [("note", "chunk_index")]

    def __str__(self):
        return f"{self.chunk_id} (note={self.note_id}, idx={self.chunk_index})"
