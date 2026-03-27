from apps.notes.services.normalize import normalize_text


def test_normalize_basic():
    result = normalize_text("# Hello World\n\nSome content here.")
    assert result["title"] == "Hello World"
    assert result["language"] == "en"
    assert result["content_hash"]
    assert result["source_type"] == "article"


def test_normalize_with_title_override():
    result = normalize_text("Some text", title="Custom Title")
    assert result["title"] == "Custom Title"


def test_normalize_collapses_blank_lines():
    text = "Line 1\n\n\n\n\nLine 2"
    result = normalize_text(text)
    assert "\n\n\n" not in result["body"]


def test_normalize_with_source_uri():
    result = normalize_text("text", source_uri="https://example.com")
    assert result["source_uri"] == "https://example.com"


def test_normalize_chinese_text():
    result = normalize_text("这是一段中文文本，用于测试语言检测功能。这段文字应该被识别为中文。")
    assert result["language"] == "zh"
