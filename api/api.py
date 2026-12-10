"""ASGI entry point. Run with:  uv run fastapi dev api/api.py"""

from restaurant_agent.api import app, create_app

__all__ = ["app", "create_app"]
