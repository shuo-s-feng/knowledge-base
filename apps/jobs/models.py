import uuid

from django.db import models


class IngestionJob(models.Model):
    JOB_TYPE_CHOICES = [
        ("create_article", "Create Article"),
        ("update_article", "Update Article"),
        ("delete_article", "Delete Article"),
        ("reindex_note", "Reindex Note"),
        ("rebuild_graph", "Rebuild Graph"),
        ("rebuild_vectors", "Rebuild Vectors"),
        ("query", "Query"),
    ]

    STATUS_CHOICES = [
        ("queued", "Queued"),
        ("running", "Running"),
        ("completed", "Completed"),
        ("failed", "Failed"),
    ]

    job_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job_type = models.CharField(max_length=30, choices=JOB_TYPE_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="queued")
    payload_json = models.JSONField(default=dict, blank=True)
    result_json = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True, default="")
    progress_pct = models.IntegerField(default=0)
    progress_step = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Job {self.job_id} [{self.job_type}] — {self.status}"


class QueryLog(models.Model):
    RETRIEVAL_MODE_CHOICES = [
        ("semantic", "Semantic"),
        ("semantic_plus_graph", "Semantic + Graph"),
        ("cypher", "Cypher"),
        ("hybrid", "Hybrid"),
    ]

    query_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    query_text = models.TextField()
    retrieval_mode = models.CharField(max_length=30, choices=RETRIEVAL_MODE_CHOICES)
    latency_ms = models.IntegerField(default=0)
    result_count = models.IntegerField(default=0)
    top_k = models.IntegerField(default=8)
    answer = models.TextField(default="", blank=True)
    summary = models.TextField(default="", blank=True)
    supporting_notes = models.JSONField(default=list, blank=True)
    provenance = models.JSONField(default=list, blank=True)
    conflicts = models.JSONField(default=list, blank=True)
    trace_steps = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Query {self.query_id} [{self.retrieval_mode}]"
