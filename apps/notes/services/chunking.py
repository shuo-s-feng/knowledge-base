import hashlib
import re
from dataclasses import dataclass

import tiktoken


@dataclass
class ChunkData:
    chunk_id: str
    chunk_index: int
    content: str
    token_count: int
    content_hash: str


# Target chunk size in tokens
MIN_CHUNK_TOKENS = 300
MAX_CHUNK_TOKENS = 700
OVERLAP_RATIO = 0.10

_encoder = None


def _get_encoder():
    global _encoder
    if _encoder is None:
        _encoder = tiktoken.get_encoding("cl100k_base")
    return _encoder


def count_tokens(text: str) -> int:
    return len(_get_encoder().encode(text))


def chunk_note(note_id: str, body: str, title: str = "") -> list[ChunkData]:
    """Split a note body into chunks.

    Strategy: split by markdown sections first, then split large sections
    by token count with overlap.
    """
    sections = _split_by_sections(body)

    chunks: list[ChunkData] = []
    chunk_index = 0

    for section in sections:
        section_tokens = count_tokens(section)

        if section_tokens <= MAX_CHUNK_TOKENS:
            # Section fits in one chunk
            if section.strip():
                chunk = _make_chunk(note_id, chunk_index, section)
                chunks.append(chunk)
                chunk_index += 1
        else:
            # Split large section into token-aware chunks with overlap
            sub_chunks = _split_by_tokens(section)
            for sub in sub_chunks:
                if sub.strip():
                    chunk = _make_chunk(note_id, chunk_index, sub)
                    chunks.append(chunk)
                    chunk_index += 1

    # If no chunks were created (empty body), create one with the title
    if not chunks and title:
        chunk = _make_chunk(note_id, 0, title)
        chunks.append(chunk)

    return chunks


def _split_by_sections(body: str) -> list[str]:
    """Split markdown by headings (##, ###, etc.)."""
    # Split on markdown headings, keeping the heading with its content
    parts = re.split(r"(?=^#{1,4}\s)", body, flags=re.MULTILINE)
    sections = [p.strip() for p in parts if p.strip()]

    if not sections:
        return [body] if body.strip() else []

    return sections


def _split_by_tokens(text: str) -> list[str]:
    """Split text into chunks of approximately MAX_CHUNK_TOKENS with overlap."""
    encoder = _get_encoder()
    tokens = encoder.encode(text)

    if len(tokens) <= MAX_CHUNK_TOKENS:
        return [text]

    overlap_tokens = int(MAX_CHUNK_TOKENS * OVERLAP_RATIO)
    stride = MAX_CHUNK_TOKENS - overlap_tokens
    chunks = []

    i = 0
    while i < len(tokens):
        end = min(i + MAX_CHUNK_TOKENS, len(tokens))
        chunk_tokens = tokens[i:end]
        chunk_text = encoder.decode(chunk_tokens)
        chunks.append(chunk_text)

        if end >= len(tokens):
            break
        i += stride

    return chunks


def _make_chunk(note_id: str, chunk_index: int, content: str) -> ChunkData:
    content = content.strip()
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return ChunkData(
        chunk_id=f"{note_id}_chunk_{chunk_index}",
        chunk_index=chunk_index,
        content=content,
        token_count=count_tokens(content),
        content_hash=content_hash,
    )
