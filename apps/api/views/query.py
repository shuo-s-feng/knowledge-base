import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers import QueryRequestSerializer
from apps.jobs.models import IngestionJob
from apps.jobs.services.job_runner import start_job_in_background

logger = logging.getLogger("apps.api")


class QueryView(APIView):
    """POST /api/query — Start a query job against the knowledge base."""

    def post(self, request):
        serializer = QueryRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        query = serializer.validated_data["query"]
        mode = serializer.validated_data["mode"]
        top_k = serializer.validated_data["top_k"]

        job = IngestionJob.objects.create(
            job_type="query",
            payload_json={"query": query, "mode": mode, "top_k": top_k},
        )
        start_job_in_background(str(job.job_id))

        return Response(
            {"job_id": str(job.job_id), "status": "queued"},
            status=status.HTTP_202_ACCEPTED,
        )
