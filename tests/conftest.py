import os
from pathlib import Path

import pytest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "kb_project.settings")


@pytest.fixture
def tmp_workspace(tmp_path):
    """Create a temporary workspace directory structure for testing."""
    for subdir in ("notes", "inbox", "cache", "exports"):
        (tmp_path / subdir).mkdir()
    return tmp_path


@pytest.fixture
def kb_config_override(settings, tmp_workspace):
    """Override KB_CONFIG settings to use a temporary workspace."""
    settings.KB_CONFIG = {
        **settings.KB_CONFIG,
        "workspace_path": str(tmp_workspace),
    }
    from apps.core.config import reset_kb_config

    reset_kb_config()
    yield settings.KB_CONFIG
    reset_kb_config()
