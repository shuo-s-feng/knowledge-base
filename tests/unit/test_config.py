import pytest

from apps.core.config import KBConfig, get_kb_config, reset_kb_config


@pytest.fixture(autouse=True)
def _reset_config():
    reset_kb_config()
    yield
    reset_kb_config()


@pytest.mark.django_db
def test_kb_config_loads_defaults(settings):
    # Override to avoid coupling to .env values
    settings.KB_CONFIG = {
        **settings.KB_CONFIG,
        "llm_model": "gpt-oss-20b",
        "enable_llm_router": False,
    }
    reset_kb_config()
    config = get_kb_config()
    assert isinstance(config, KBConfig)
    assert config.llm_model == "gpt-oss-20b"
    assert config.embedding_model == "BAAI/bge-m3"
    assert config.default_top_k == 8
    assert config.enable_text2cypher is False
    assert config.enable_llm_router is False


@pytest.mark.django_db
def test_kb_config_is_singleton():
    config1 = get_kb_config()
    config2 = get_kb_config()
    assert config1 is config2


@pytest.mark.django_db
def test_kb_config_reset():
    config1 = get_kb_config()
    reset_kb_config()
    config2 = get_kb_config()
    assert config1 is not config2
    assert config1 == config2
