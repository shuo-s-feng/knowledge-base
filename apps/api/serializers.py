from rest_framework import serializers


class IngestRawSerializer(serializers.Serializer):
    text = serializers.CharField()
    title = serializers.CharField(required=False, default="")
    source_uri = serializers.CharField(required=False, default="")
    source_type = serializers.CharField(required=False, default="article")


class IngestFileSerializer(serializers.Serializer):
    file = serializers.FileField()
    source_uri = serializers.CharField(required=False, default="")
    source_type = serializers.CharField(required=False, default="article")


class QueryRequestSerializer(serializers.Serializer):
    query = serializers.CharField()
    mode = serializers.ChoiceField(
        choices=["auto", "semantic", "semantic_plus_graph", "cypher", "hybrid"],
        default="auto",
    )
    top_k = serializers.IntegerField(required=False, default=8)


class NoteReferenceSerializer(serializers.Serializer):
    note_id = serializers.CharField()
    title = serializers.CharField()


class ProvenanceSerializer(serializers.Serializer):
    note_id = serializers.CharField()
    chunk_id = serializers.CharField()


class ConflictSerializer(serializers.Serializer):
    description = serializers.CharField()
    note_ids = serializers.ListField(child=serializers.CharField(), required=False)


class QueryResponseSerializer(serializers.Serializer):
    query_id = serializers.CharField()
    mode_used = serializers.CharField()
    summary = serializers.CharField()
    answer = serializers.CharField()
    supporting_notes = NoteReferenceSerializer(many=True)
    provenance = ProvenanceSerializer(many=True)
    conflicts = ConflictSerializer(many=True)
    latency_ms = serializers.IntegerField()


class JobStatusSerializer(serializers.Serializer):
    job_id = serializers.UUIDField()
    job_type = serializers.CharField()
    status = serializers.CharField()
    error = serializers.CharField()
    result = serializers.JSONField()
    created_at = serializers.DateTimeField()
    started_at = serializers.DateTimeField(allow_null=True)
    finished_at = serializers.DateTimeField(allow_null=True)


class IngestArticleSerializer(serializers.Serializer):
    text = serializers.CharField()
    title = serializers.CharField(required=False, default="")
    source_uri = serializers.CharField(required=False, default="")
    source_type = serializers.CharField(required=False, default="article")


class NoteSerializer(serializers.Serializer):
    note_id = serializers.CharField()
    title = serializers.CharField()
    path = serializers.CharField()
    language = serializers.CharField()
    status = serializers.CharField()
    source_type = serializers.CharField()
    source_uri = serializers.CharField()
    tags = serializers.ListField(child=serializers.CharField())
    article_count = serializers.IntegerField()
    article_ids = serializers.ListField(child=serializers.CharField())
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()
    indexed_at = serializers.DateTimeField(allow_null=True)
