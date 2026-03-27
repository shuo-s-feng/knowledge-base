from apps.vector.services.qdrant_client import QdrantAdapter

COLLECTION_NOTE_CHUNKS = "note_chunks"


def ensure_note_chunks_collection(adapter: QdrantAdapter, vector_size: int) -> None:
    """Ensure the note_chunks collection exists with the correct configuration."""
    adapter.ensure_collection(COLLECTION_NOTE_CHUNKS, vector_size)
