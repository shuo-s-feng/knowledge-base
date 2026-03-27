from __future__ import annotations

import re

from ulid import ULID


def resolve_entity_id(name: str, entity_type: str) -> str:
    """Generate a deterministic entity_id from canonical name and type.

    For MVP, uses exact-name merge: same canonical name + type = same entity.
    """
    canonical = canonical_name(name)
    # Use a deterministic ID based on the canonical form
    key = f"{entity_type}::{canonical}"
    # Hash to a stable ID
    import hashlib

    h = hashlib.sha256(key.encode()).hexdigest()[:26]
    return f"entity_{h}"


def canonical_name(name: str) -> str:
    """Normalize an entity name to its canonical form.

    Lowercase, strip whitespace, collapse internal spaces.
    """
    name = name.strip().lower()
    name = re.sub(r"\s+", " ", name)
    return name
