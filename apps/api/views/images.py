from pathlib import Path

from django.http import FileResponse, Http404
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.notes.models import Image
from apps.notes.services.images import save_image


class ImageServeView(APIView):
    """GET /api/images/<image_id> — Serve a stored image file."""

    def get(self, request, image_id):
        image = Image.objects.filter(pk=image_id).first()
        if image is None:
            raise Http404
        path = Path(image.filename)
        if not path.exists():
            raise Http404
        return FileResponse(open(path, "rb"), content_type=image.content_type)


class ImageUploadView(APIView):
    """POST /api/images — Upload an image file directly."""

    parser_classes = [MultiPartParser]

    def post(self, request):
        uploaded = request.FILES.get("file")
        if not uploaded:
            return Response({"error": "No file provided"}, status=400)

        image_id, _ = save_image(
            uploaded.read(),
            uploaded.name,
            uploaded.content_type or "image/png",
            article_id=request.data.get("article_id"),
        )
        return Response({"image_id": image_id, "url": f"/api/images/{image_id}"}, status=201)
