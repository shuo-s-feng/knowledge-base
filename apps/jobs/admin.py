from django.contrib import admin

from apps.jobs.models import IngestionJob, QueryLog


@admin.register(IngestionJob)
class IngestionJobAdmin(admin.ModelAdmin):
    list_display = ("job_id", "job_type", "status", "created_at", "finished_at")
    list_filter = ("job_type", "status")
    search_fields = ("job_id",)
    readonly_fields = ("job_id", "created_at", "result_json")


@admin.register(QueryLog)
class QueryLogAdmin(admin.ModelAdmin):
    list_display = (
        "query_id",
        "query_text",
        "retrieval_mode",
        "latency_ms",
        "result_count",
        "created_at",
    )
    list_filter = ("retrieval_mode",)
    search_fields = ("query_text",)
    readonly_fields = ("query_id", "created_at")
