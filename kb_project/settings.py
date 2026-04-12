import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "insecure-dev-key-change-me")

DEBUG = os.environ.get("DJANGO_DEBUG", "true").lower() in ("true", "1", "yes")

ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "apps.core",
    "apps.notes",
    "apps.graph",
    "apps.vector",
    "apps.llm",
    "apps.retrieval",
    "apps.api",
    "apps.jobs",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

CORS_ALLOW_ALL_ORIGINS = True

ROOT_URLCONF = "kb_project.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "kb_project.wsgi.application"

# Database — SQLite for local-first MVP
_sqlite_path = os.environ.get("KB_SQLITE_PATH", str(BASE_DIR / "workspace" / "cache" / "kb.db"))
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": _sqlite_path,
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Static files
STATIC_URL = "static/"

# Max upload size for image uploads (10 MB)
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# REST Framework
REST_FRAMEWORK = {
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
}

# Knowledge Base configuration
KB_CONFIG = {
    "workspace_path": os.environ.get("KB_WORKSPACE", str(BASE_DIR / "workspace")),
    "neo4j_uri": os.environ.get("KB_NEO4J_URI", "bolt://localhost:7687"),
    "neo4j_username": os.environ.get("KB_NEO4J_USERNAME", "neo4j"),
    "neo4j_password": os.environ.get("KB_NEO4J_PASSWORD", "please-change-me"),
    "qdrant_url": os.environ.get("KB_QDRANT_URL", "http://localhost:6333"),
    "llm_base_url": os.environ.get("KB_LLM_BASE_URL", "http://localhost:11434/v1"),
    "llm_model": os.environ.get("KB_LLM_MODEL", "gpt-oss:20b"),
    "embedding_model": os.environ.get("KB_EMBEDDING_MODEL", "BAAI/bge-m3"),
    "embedding_device": os.environ.get("KB_EMBEDDING_DEVICE", "cpu"),
    "default_top_k": int(os.environ.get("KB_DEFAULT_TOP_K", "8")),
    "enable_text2cypher": os.environ.get("KB_ENABLE_TEXT2CYPHER", "false").lower() == "true",
    "enable_llm_router": os.environ.get("KB_ENABLE_LLM_ROUTER", "false").lower() == "true",
    "decay_enabled": os.environ.get("KB_DECAY_ENABLED", "false").lower() == "true",
    "decay_default_lambda": float(os.environ.get("KB_DECAY_DEFAULT_LAMBDA", "0.002")),
    "decay_floor": float(os.environ.get("KB_DECAY_FLOOR", "0.1")),
    "decay_review_threshold": float(os.environ.get("KB_DECAY_REVIEW_THRESHOLD", "0.3")),
    "credibility_enabled": os.environ.get("KB_CREDIBILITY_ENABLED", "false").lower() == "true",
    "credibility_default": float(os.environ.get("KB_CREDIBILITY_DEFAULT", "0.8")),
    "enable_image_understanding": os.environ.get("KB_IMAGE_UNDERSTANDING", "false").lower() == "true",
    "image_caption_model": os.environ.get("KB_IMAGE_CAPTION_MODEL", "microsoft/Florence-2-base"),
    "image_caption_device": os.environ.get("KB_IMAGE_CAPTION_DEVICE", "cpu"),
    "image_embedding_model": os.environ.get("KB_IMAGE_EMBEDDING_MODEL", "jinaai/jina-clip-v2"),
    "image_embedding_device": os.environ.get("KB_IMAGE_EMBEDDING_DEVICE", "cpu"),
}

# Logging
(BASE_DIR / "logs").mkdir(exist_ok=True)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
        "ring_buffer": {
            "class": "apps.core.log_buffer.RingBufferHandler",
            "level": "DEBUG",
            "formatter": "verbose",
        },
        "file": {
            "class": "logging.handlers.TimedRotatingFileHandler",
            "filename": str(BASE_DIR / "logs" / "app.log"),
            "when": "midnight",
            "backupCount": 30,
            "formatter": "verbose",
            "level": "INFO",
        },
    },
    "loggers": {
        "apps": {
            "handlers": ["console", "ring_buffer", "file"],
            "level": "DEBUG" if DEBUG else "INFO",
            "propagate": False,
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "WARNING",
    },
}
