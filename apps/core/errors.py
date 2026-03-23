class KBError(Exception):
    """Base exception for all knowledge base errors."""

    code = "kb_error"


class ConfigError(KBError):
    code = "config_error"


class StorageError(KBError):
    code = "storage_error"


class IndexError(KBError):
    code = "index_error"


class LLMError(KBError):
    code = "llm_error"


class RetrievalError(KBError):
    code = "retrieval_error"
