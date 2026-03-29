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


class DuplicateContentError(KBError):
    code = "duplicate_content"

    def __init__(self, entity_type: str, existing_id: str):
        self.entity_type = entity_type
        self.existing_id = existing_id
        super().__init__(f"{entity_type} duplicates existing canonical record {existing_id}")
