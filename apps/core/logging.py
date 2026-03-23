import logging


def get_logger(name: str) -> logging.Logger:
    """Get a logger namespaced under the apps hierarchy."""
    if not name.startswith("apps."):
        name = f"apps.{name}"
    return logging.getLogger(name)
