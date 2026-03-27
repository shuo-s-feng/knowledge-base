from apps.graph.services.resolver import canonical_name, resolve_entity_id


def test_canonical_name_lowercase():
    assert canonical_name("GraphRAG") == "graphrag"


def test_canonical_name_strip_whitespace():
    assert canonical_name("  Graph RAG  ") == "graph rag"


def test_canonical_name_collapse_spaces():
    assert canonical_name("Graph   RAG   System") == "graph rag system"


def test_resolve_entity_id_deterministic():
    id1 = resolve_entity_id("GraphRAG", "technology")
    id2 = resolve_entity_id("GraphRAG", "technology")
    assert id1 == id2


def test_resolve_entity_id_different_types():
    id1 = resolve_entity_id("Python", "technology")
    id2 = resolve_entity_id("Python", "concept")
    assert id1 != id2


def test_resolve_entity_id_case_insensitive():
    id1 = resolve_entity_id("GraphRAG", "technology")
    id2 = resolve_entity_id("graphrag", "technology")
    assert id1 == id2
