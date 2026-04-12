"""Tests for the web content extraction service."""

from unittest.mock import patch

from apps.notes.services.content_extractor import extract_web_content


class TestExtractWebContent:
    """Tests for extract_web_content()."""

    @patch("apps.notes.services.content_extractor.trafilatura")
    def test_returns_extracted_content(self, mock_traf):
        mock_traf.fetch_url.return_value = "<html><body><p>Real content here.</p></body></html>"
        mock_traf.extract.return_value = "Real content here. " * 10  # > 100 chars

        result = extract_web_content("https://example.com/article", raw_fallback="boilerplate junk")

        mock_traf.fetch_url.assert_called_once_with("https://example.com/article")
        mock_traf.extract.assert_called_once()
        assert result == "Real content here. " * 10

    @patch("apps.notes.services.content_extractor.trafilatura")
    def test_falls_back_when_download_fails(self, mock_traf):
        mock_traf.fetch_url.return_value = None

        result = extract_web_content("https://example.com/broken", raw_fallback="fallback text")

        assert result == "fallback text"

    @patch("apps.notes.services.content_extractor.trafilatura")
    def test_falls_back_when_extraction_too_short(self, mock_traf):
        mock_traf.fetch_url.return_value = "<html></html>"
        mock_traf.extract.return_value = "tiny"

        result = extract_web_content("https://example.com/empty", raw_fallback="original content")

        assert result == "original content"

    @patch("apps.notes.services.content_extractor.trafilatura")
    def test_falls_back_when_extraction_is_none(self, mock_traf):
        mock_traf.fetch_url.return_value = "<html></html>"
        mock_traf.extract.return_value = None

        result = extract_web_content("https://example.com/none", raw_fallback="original")

        assert result == "original"

    @patch("apps.notes.services.content_extractor.trafilatura")
    def test_falls_back_on_exception(self, mock_traf):
        mock_traf.fetch_url.side_effect = ConnectionError("network error")

        result = extract_web_content("https://example.com/fail", raw_fallback="safe fallback")

        assert result == "safe fallback"

    @patch("apps.notes.services.content_extractor.trafilatura")
    def test_extract_called_with_correct_options(self, mock_traf):
        mock_traf.fetch_url.return_value = "<html><body>Content</body></html>"
        mock_traf.extract.return_value = "Extracted content. " * 10

        extract_web_content("https://example.com/opts")

        _, kwargs = mock_traf.extract.call_args
        assert kwargs["include_links"] is True
        assert kwargs["include_tables"] is True
        assert kwargs["favor_precision"] is True

    @patch("apps.notes.services.content_extractor.trafilatura")
    def test_falls_back_when_extraction_is_session_junk(self, mock_traf):
        mock_traf.fetch_url.return_value = "<html></html>"
        junk = (
            "You signed in with another tab or window. "
            "Reload to refresh your session. "
            "You signed out in another tab or window. "
            "Reload to refresh your session."
        )
        mock_traf.extract.return_value = junk

        result = extract_web_content("https://example.com/junk", raw_fallback="real content")

        assert result == "real content"
