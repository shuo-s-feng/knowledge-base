from django.urls import path

from apps.api.views.admin_views import JobListView, JobStatusView, ReindexView
from apps.api.views.graph import ArticleSubgraphView, GraphDataView
from apps.api.views.logs import LogsView
from apps.api.views.articles import ArticleActiveJobView, ArticleDetailView, ArticleListView
from apps.api.views.images import ImageServeView, ImageUploadView
from apps.api.views.notes import NoteDetailView, NoteListView
from apps.api.views.query import QueryView
from apps.api.views.query_results import QueryResultDetailView, QueryResultListView

urlpatterns = [
    path("query", QueryView.as_view(), name="query"),
    path("articles", ArticleListView.as_view(), name="article-list"),
    path("articles/<str:article_id>", ArticleDetailView.as_view(), name="article-detail"),
    path("articles/<str:article_id>/active-job", ArticleActiveJobView.as_view(), name="article-active-job"),
    path("articles/<str:article_id>/graph", ArticleSubgraphView.as_view(), name="article-graph"),
    path("notes", NoteListView.as_view(), name="notes-list"),
    path("notes/<str:note_id>", NoteDetailView.as_view(), name="note-detail"),
    path("jobs", JobListView.as_view(), name="job-list"),
    path("jobs/<uuid:job_id>", JobStatusView.as_view(), name="job-status"),
    path("reindex/<str:note_id>", ReindexView.as_view(), name="reindex"),
    path("query-results", QueryResultListView.as_view(), name="query-result-list"),
    path("query-results/<uuid:query_id>", QueryResultDetailView.as_view(), name="query-result-detail"),
    path("images", ImageUploadView.as_view(), name="image-upload"),
    path("images/<str:image_id>", ImageServeView.as_view(), name="image-serve"),
    path("graph", GraphDataView.as_view(), name="graph-data"),
    path("logs", LogsView.as_view(), name="logs"),
]
