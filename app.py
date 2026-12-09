"""Compatibility entry point for hosts still started with ``uvicorn app:app``."""

from services.api.main import app  # noqa: F401
