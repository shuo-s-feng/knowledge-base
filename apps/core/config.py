from dataclasses import dataclass, field
from pathlib import Path

_kb_config_instance = None


@dataclass(frozen=True)
class KBConfig:
    workspace_path: Path = field(default_factory=lambda: Path("./workspace"))
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_username: str = "neo4j"
    neo4j_password: str = "please-change-me"
    qdrant_url: str = "http://localhost:6333"
    llm_base_url: str = "http://localhost:8000/v1"
    llm_model: str = "gpt-oss-20b"
    embedding_model: str = "BAAI/bge-m3"
    embedding_device: str = "cpu"
    default_top_k: int = 8
    enable_text2cypher: bool = False
    enable_llm_router: bool = False
    decay_enabled: bool = False
    decay_default_lambda: float = 0.002
    decay_floor: float = 0.1
    decay_review_threshold: float = 0.3
    credibility_enabled: bool = False
    credibility_default: float = 0.8
    enable_image_understanding: bool = False
    image_caption_model: str = "microsoft/Florence-2-base"
    image_caption_device: str = "cpu"
    image_embedding_model: str = "jinaai/jina-clip-v2"
    image_embedding_device: str = "cpu"


def get_kb_config() -> KBConfig:
    global _kb_config_instance
    if _kb_config_instance is not None:
        return _kb_config_instance

    from django.conf import settings

    raw = getattr(settings, "KB_CONFIG", {})
    _kb_config_instance = KBConfig(
        workspace_path=Path(raw.get("workspace_path", "./workspace")),
        neo4j_uri=raw.get("neo4j_uri", "bolt://localhost:7687"),
        neo4j_username=raw.get("neo4j_username", "neo4j"),
        neo4j_password=raw.get("neo4j_password", "please-change-me"),
        qdrant_url=raw.get("qdrant_url", "http://localhost:6333"),
        llm_base_url=raw.get("llm_base_url", "http://localhost:8000/v1"),
        llm_model=raw.get("llm_model", "gpt-oss-20b"),
        embedding_model=raw.get("embedding_model", "BAAI/bge-m3"),
        embedding_device=raw.get("embedding_device", "cpu"),
        default_top_k=int(raw.get("default_top_k", 8)),
        enable_text2cypher=raw.get("enable_text2cypher", False),
        enable_llm_router=raw.get("enable_llm_router", False),
        decay_enabled=raw.get("decay_enabled", False),
        decay_default_lambda=float(raw.get("decay_default_lambda", 0.002)),
        decay_floor=float(raw.get("decay_floor", 0.1)),
        decay_review_threshold=float(raw.get("decay_review_threshold", 0.3)),
        credibility_enabled=raw.get("credibility_enabled", False),
        credibility_default=float(raw.get("credibility_default", 0.8)),
        enable_image_understanding=raw.get("enable_image_understanding", False),
        image_caption_model=raw.get("image_caption_model", "microsoft/Florence-2-base"),
        image_caption_device=raw.get("image_caption_device", "cpu"),
        image_embedding_model=raw.get("image_embedding_model", "jinaai/jina-clip-v2"),
        image_embedding_device=raw.get("image_embedding_device", "cpu"),
    )
    return _kb_config_instance


def reset_kb_config():
    """Reset the cached config instance. Useful for testing."""
    global _kb_config_instance
    _kb_config_instance = None
