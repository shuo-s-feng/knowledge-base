from django.urls import path

from apps.api.views.admin_views import JobStatusView, ReindexView
from apps.api.views.articles import ArticleDetailView, ArticleListView
from apps.api.views.ingest import IngestFileView, IngestRawView
from apps.api.views.notes import NoteDetailView, NoteListView
from apps.api.views.query import QueryView
from apps.api.views.query_results import QueryResultDetailView, QueryResultListView

urlpatterns = [
    path("ingest/raw", IngestRawView.as_view(), name="ingest-raw"),
    path("ingest/file", IngestFileView.as_view(), name="ingest-file"),
    path("query", QueryView.as_view(), name="query"),
    path("articles", ArticleListView.as_view(), name="article-list"),
    path("articles/<str:article_id>", ArticleDetailView.as_view(), name="article-detail"),
    path("notes", NoteListView.as_view(), name="notes-list"),
    path("notes/<str:note_id>", NoteDetailView.as_view(), name="note-detail"),
    path("jobs/<uuid:job_id>", JobStatusView.as_view(), name="job-status"),
    path("reindex/<str:note_id>", ReindexView.as_view(), name="reindex"),
    path("query-results", QueryResultListView.as_view(), name="query-result-list"),
    path("query-results/<uuid:query_id>", QueryResultDetailView.as_view(), name="query-result-detail"),
]
