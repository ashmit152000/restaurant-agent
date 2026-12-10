import shutil
from pathlib import Path

import pytest

from restaurant_agent.config import PROJECT_ROOT, Settings
from restaurant_agent.llm import RuleBasedOrderParser
from restaurant_agent.menu import Menu
from restaurant_agent.service import OrderService


class Scripted:
    """Deterministic stand-in for the 60/40 probability function.

    Returns the scripted outcomes in order, then ``default`` once they run out."""

    def __init__(self, *outcomes: bool, default: bool = True):
        self.outcomes = list(outcomes)
        self.default = default
        self.calls = 0

    def __call__(self) -> bool:
        self.calls += 1
        return self.outcomes.pop(0) if self.outcomes else self.default


@pytest.fixture
def menu_path(tmp_path: Path) -> Path:
    dst = tmp_path / "menu.json"
    shutil.copy(PROJECT_ROOT / "data" / "menu.json", dst)
    return dst


@pytest.fixture
def make_service(menu_path):
    def _make(cook=(), serve=(), parser_cls=RuleBasedOrderParser, **overrides) -> OrderService:
        settings = Settings(menu_path=menu_path, llm_provider="rule", **overrides)
        menu = Menu(menu_path)
        return OrderService(
            settings=settings,
            menu=menu,
            parser=parser_cls(menu),
            cook_chance=Scripted(*cook),
            serve_chance=Scripted(*serve),
        )

    return _make


class Chat:
    """Small helper to drive a session and inspect it."""

    def __init__(self, service: OrderService):
        self.service = service
        self.turn = service.start_session()
        self.sid = self.turn["session_id"]

    def say(self, text: str) -> dict:
        self.turn = self.service.send_message(self.sid, text)
        return self.turn

    @property
    def debug(self) -> dict:
        return self.service.debug_session(self.sid)

    @property
    def statuses(self) -> list[str]:
        return [e["status"] for e in self.debug["events"]]


@pytest.fixture
def chat(make_service):
    def _chat(**kwargs) -> Chat:
        return Chat(make_service(**kwargs))

    return _chat
