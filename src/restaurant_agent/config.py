"""Central configuration. Every value can be overridden with an environment variable."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RESTAURANT_NAME = "RAAYS FOOD INC."
AGENT_NAME = "OCTIVIA"


def _env_float(name: str, default: float) -> float:
    return float(os.getenv(name, default))


def _env_int(name: str, default: int) -> int:
    return int(os.getenv(name, default))


@dataclass(frozen=True)
class Settings:
    menu_path: Path = field(
        default_factory=lambda: Path(os.getenv("MENU_PATH", PROJECT_ROOT / "data" / "menu.json"))
    )
    # When true, stock that is consumed by successful cooking is written back to menu.json.
    persist_stock: bool = field(
        default_factory=lambda: os.getenv("PERSIST_STOCK", "false").lower() == "true"
    )

    # Retry limits: the number of failures allowed at each stage before the session ends.
    max_order_retries: int = field(default_factory=lambda: _env_int("MAX_ORDER_RETRIES", 3))
    max_cook_retries: int = field(default_factory=lambda: _env_int("MAX_COOK_RETRIES", 2))
    max_serve_retries: int = field(default_factory=lambda: _env_int("MAX_SERVE_RETRIES", 2))

    # Probability function: 60% success / 40% failure.
    cook_success_rate: float = field(default_factory=lambda: _env_float("COOK_SUCCESS_RATE", 0.6))
    serve_success_rate: float = field(default_factory=lambda: _env_float("SERVE_SUCCESS_RATE", 0.6))

    # LLM provider: "openrouter" (default, free models), "openai", or "rule" (offline, no API key).
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "openrouter").lower())

    # OpenRouter (OpenAI-compatible). "openrouter/free" routes to whichever free model is
    # available; pin a specific one with e.g. OPENROUTER_MODEL=meta/muse-ember-1.1:free
    openrouter_model: str = field(default_factory=lambda: os.getenv("OPENROUTER_MODEL", "openrouter/free"))
    openrouter_base_url: str = field(
        default_factory=lambda: os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    )

    # OpenAI (only used when LLM_PROVIDER=openai)
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4.1-mini"))

    @property
    def llm_model(self) -> str:
        return self.openrouter_model if self.llm_provider == "openrouter" else self.openai_model

    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
    )


def get_settings() -> Settings:
    return Settings()
