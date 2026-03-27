from django.urls import path

from apps.api.views.admin_views import JobStatusView, ReindexView
from apps.api.views.ingest import IngestFileView, IngestRawView
from apps.api.views.notes import NoteDetailView
from apps.api.views.query import QueryView

urlpatterns = [
    path("ingest/raw", IngestRawView.as_view(), name="ingest-raw"),
    path("ingest/file", IngestFileView.as_view(), name="ingest-file"),
    path("query", QueryView.as_view(), name="query"),
    path("notes/<str:note_id>", NoteDetailView.as_view(), name="note-detail"),
    path("jobs/<uuid:job_id>", JobStatusView.as_view(), name="job-status"),
    path("reindex/<str:note_id>", ReindexView.as_view(), name="reindex"),
]
