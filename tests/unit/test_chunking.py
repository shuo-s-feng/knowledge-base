from apps.notes.services.chunking import ChunkData, chunk_note, count_tokens


def test_count_tokens():
    assert count_tokens("hello world") > 0
    assert count_tokens("") == 0


def test_chunk_short_note():
    body = "# Summary\n\nThis is a short note about testing."
    chunks = chunk_note("note_test", body, title="Test")
    assert len(chunks) >= 1
    assert all(isinstance(c, ChunkData) for c in chunks)
    assert chunks[0].chunk_id == "note_test_chunk_0"
    assert chunks[0].chunk_index == 0
    assert chunks[0].token_count > 0
    assert chunks[0].content_hash


def test_chunk_preserves_content():
    body = "# Section A\n\nContent about A.\n\n# Section B\n\nContent about B."
    chunks = chunk_note("note_test", body)
    all_text = " ".join(c.content for c in chunks)
    assert "Content about A" in all_text
    assert "Content about B" in all_text


def test_chunk_splits_sections():
    body = "# Section 1\n\nFirst section.\n\n## Section 2\n\nSecond section."
    chunks = chunk_note("note_test", body)
    assert len(chunks) >= 2


def test_chunk_large_text():
    # Create a text that exceeds MAX_CHUNK_TOKENS
    body = "This is a sentence about knowledge bases. " * 200
    chunks = chunk_note("note_test", body)
    assert len(chunks) > 1
    for chunk in chunks:
        assert chunk.token_count <= 750  # Allow small margin over MAX


def test_chunk_ids_are_sequential():
    body = "# A\n\nContent A.\n\n# B\n\nContent B.\n\n# C\n\nContent C."
    chunks = chunk_note("note_test", body)
    for i, chunk in enumerate(chunks):
        assert chunk.chunk_index == i
        assert chunk.chunk_id == f"note_test_chunk_{i}"


def test_chunk_empty_body_with_title():
    chunks = chunk_note("note_test", "", title="Fallback Title")
    assert len(chunks) == 1
    assert "Fallback Title" in chunks[0].content


def test_chunk_content_hashes_unique():
    body = "# A\n\nUnique content A.\n\n# B\n\nDifferent content B."
    chunks = chunk_note("note_test", body)
    hashes = [c.content_hash for c in chunks]
    assert len(set(hashes)) == len(hashes)
