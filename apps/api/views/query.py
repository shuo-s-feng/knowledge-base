import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.api.serializers import QueryRequestSerializer

logger = logging.getLogger("apps.api")


class QueryView(APIView):
    """POST /api/query — Answer a question against the knowledge base."""

    def post(self, request):
        serializer = QueryRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        query = serializer.validated_data["query"]
        mode = serializer.validated_data["mode"]
        top_k = serializer.validated_data["top_k"]

        try:
            from apps.retrieval.services.factory import build_query_service

            query_service = build_query_service()
            response = query_service.answer_query(query=query, mode=mode, top_k=top_k)

            return Response(
                {
                    "query_id": response.query_id,
                    "mode_used": response.mode_used,
                    "summary": response.summary,
                    "answer": response.answer,
                    "supporting_notes": response.supporting_notes,
                    "provenance": response.provenance,
                    "conflicts": response.conflicts,
                    "image_results": response.image_results,
                    "latency_ms": response.latency_ms,
                },
                status=status.HTTP_200_OK,
            )
        except Exception as e:
            logger.error("Query failed: %s", e)
            return Response(
                {"error": str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
