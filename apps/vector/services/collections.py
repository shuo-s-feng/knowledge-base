from apps.vector.services.qdrant_client import QdrantAdapter

COLLECTION_NOTE_CHUNKS = "note_chunks"
COLLECTION_IMAGE_VECTORS = "image_vectors"


def ensure_note_chunks_collection(adapter: QdrantAdapter, vector_size: int) -> None:
    """Ensure the note_chunks collection exists with the correct configuration."""
    adapter.ensure_collection(COLLECTION_NOTE_CHUNKS, vector_size)


def ensure_image_vectors_collection(adapter: QdrantAdapter, vector_size: int) -> None:
    """Ensure the image_vectors collection exists with the correct configuration."""
    adapter.ensure_collection(COLLECTION_IMAGE_VECTORS, vector_size)
