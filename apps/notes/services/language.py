import re


def detect_language(text: str) -> str:
    """Simple heuristic language detection.

    Returns ISO 639-1 code. Defaults to 'en'.
    For MVP, detects CJK characters for zh/ja/ko, otherwise defaults to en.
    """
    if not text:
        return "en"

    # Sample first 1000 chars
    sample = text[:1000]

    # Count CJK characters
    cjk_count = len(re.findall(r"[\u4e00-\u9fff]", sample))
    # Count Japanese-specific (hiragana/katakana)
    ja_count = len(re.findall(r"[\u3040-\u309f\u30a0-\u30ff]", sample))
    # Count Korean-specific (hangul)
    ko_count = len(re.findall(r"[\uac00-\ud7af\u1100-\u11ff]", sample))

    total_chars = len(sample.replace(" ", "").replace("\n", ""))
    if total_chars == 0:
        return "en"

    cjk_ratio = (cjk_count + ja_count + ko_count) / total_chars

    if cjk_ratio > 0.2:
        if ja_count > ko_count and ja_count > 0:
            return "ja"
        if ko_count > ja_count and ko_count > 0:
            return "ko"
        return "zh"

    return "en"
