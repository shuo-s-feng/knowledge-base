import re

import yaml

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)---\s*\n", re.DOTALL)


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Parse YAML frontmatter from a Markdown string.

    Returns (metadata_dict, body_text). If no frontmatter is found,
    returns an empty dict and the original text.
    """
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}, text

    raw_yaml = match.group(1)
    metadata = yaml.safe_load(raw_yaml) or {}
    body = text[match.end():]
    return metadata, body


def render_frontmatter(metadata: dict, body: str) -> str:
    """Render metadata dict and body into a Markdown string with YAML frontmatter."""
    yaml_str = yaml.dump(
        metadata,
        default_flow_style=False,
        allow_unicode=True,
        sort_keys=False,
    )
    return f"---\n{yaml_str}---\n\n{body}"
