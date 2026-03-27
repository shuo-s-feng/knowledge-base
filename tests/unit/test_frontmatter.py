from apps.notes.services.frontmatter import parse_frontmatter, render_frontmatter


def test_parse_frontmatter_basic():
    text = "---\ntitle: Test Note\ntags:\n  - a\n  - b\n---\n\n# Body\n\nHello"
    meta, body = parse_frontmatter(text)
    assert meta["title"] == "Test Note"
    assert meta["tags"] == ["a", "b"]
    assert body.strip() == "# Body\n\nHello"


def test_parse_frontmatter_no_frontmatter():
    text = "Just plain text\nwith no frontmatter"
    meta, body = parse_frontmatter(text)
    assert meta == {}
    assert body == text


def test_parse_frontmatter_empty_metadata():
    text = "---\n---\n\nBody text"
    meta, body = parse_frontmatter(text)
    assert meta == {}
    assert body.strip() == "Body text"


def test_render_frontmatter():
    meta = {"title": "My Note", "tags": ["x", "y"]}
    body = "# Content\n\nSome text"
    result = render_frontmatter(meta, body)
    assert result.startswith("---\n")
    assert "title: My Note" in result
    assert "# Content" in result


def test_roundtrip():
    meta = {"title": "Roundtrip", "status": "active", "tags": ["test"]}
    body = "# Hello World\n\nThis is a test."
    rendered = render_frontmatter(meta, body)
    parsed_meta, parsed_body = parse_frontmatter(rendered)
    assert parsed_meta["title"] == meta["title"]
    assert parsed_meta["status"] == meta["status"]
    assert parsed_meta["tags"] == meta["tags"]
    assert "Hello World" in parsed_body
