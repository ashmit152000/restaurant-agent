"""Unit tests: probability function, menu lookup, LLM parser. IDs match docs/TEST_CASES.md."""

import random
from types import SimpleNamespace

import pytest

from restaurant_agent.chance import probability_check
from restaurant_agent.config import Settings
from restaurant_agent.llm import (
    DecisionResult,
    FallbackOrderParser,
    LLMOrderParser,
    build_parser,
    OrderExtraction,
    RuleBasedOrderParser,
)
from restaurant_agent.menu import Menu

# ============================================================== probability function


def test_tc25_probability_is_60_40():
    rng = random.Random(42)
    n = 20_000
    wins = sum(probability_check(0.6, rng) for _ in range(n))
    assert 0.58 < wins / n < 0.62


def test_tc26_probability_edges():
    assert all(probability_check(1.0) for _ in range(100))
    assert not any(probability_check(0.0) for _ in range(100))
    with pytest.raises(ValueError):
        probability_check(1.5)


# ============================================================== menu


@pytest.mark.parametrize(
    "query,expected",
    [
        ("Margherita Pizza", "M001"),
        ("margherita pizzas", "M001"),
        ("BIRYANI", "M003"),
        ("dosas", "M006"),
        ("fish & chips", "M012"),
        ("pbm", "M004"),
        ("sushi", None),
        ("", None),
    ],
)
def test_tc27_menu_lookup(menu_path, query, expected):
    item = Menu(menu_path).find(query)
    assert (item.id if item else None) == expected


def test_tc28_stock_persists_only_when_enabled(menu_path):
    Menu(menu_path).consume("M001", 2)
    assert Menu(menu_path).get("M001").available_qty == 10
    Menu(menu_path, persist=True).consume("M001", 2)
    assert Menu(menu_path).get("M001").available_qty == 8


# ============================================================== LLM parser


class FakeOpenAI:
    """Mimics client.chat.completions.parse(...) and .create(...) of an OpenAI-compatible API."""

    def __init__(self, result=None, error: Exception | None = None, json_text: str | None = None):
        self.result, self.error, self.json_text = result, error, json_text
        self.calls, self.create_calls = [], []
        self.chat = SimpleNamespace(completions=SimpleNamespace(parse=self._parse, create=self._create))

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=self.result))])

    def _create(self, **kwargs):
        self.create_calls.append(kwargs)
        if self.json_text is None:
            raise RuntimeError("API down")
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.json_text))])


def test_tc29_openai_parser_sends_menu_and_schema(menu_path):
    menu = Menu(menu_path)
    expected = OrderExtraction(intent="order", dish_name="Chicken Biryani", quantity=2, multiple_dishes=False)
    client = FakeOpenAI(expected)
    parser = LLMOrderParser(menu, model="test-model", client=client, extra_body={"provider": {"require_parameters": True}})
    assert parser.extract_order("2 biriyanis pls") == expected
    call = client.calls[0]
    assert call["model"] == "test-model"
    assert call["response_format"] is OrderExtraction
    assert "Chicken Biryani" in call["messages"][0]["content"]
    assert "OCTIVIA" in call["messages"][0]["content"]
    assert call["extra_body"] == {"provider": {"require_parameters": True}}


def test_tc30_openai_decision_shortcut_skips_llm(menu_path):
    client = FakeOpenAI(DecisionResult(choice="end", contains_new_order=False))
    parser = LLMOrderParser(Menu(menu_path), model="m", client=client)
    assert parser.classify_decision("accept_partial", ["accept_partial", "new_order", "end"]).choice == "accept_partial"
    assert parser.classify_decision("3", ["accept_partial", "new_order", "end"]).choice == "end"
    assert client.calls == []
    parser.classify_decision("I'd rather go home", ["new_order", "end"])
    assert len(client.calls) == 1


def test_tc31_llm_error_falls_back_to_rules(menu_path):
    menu = Menu(menu_path)
    broken = LLMOrderParser(menu, model="m", client=FakeOpenAI(error=RuntimeError("API down")))
    parser = FallbackOrderParser(broken, RuleBasedOrderParser(menu))
    out = parser.extract_order("3 garlic naan")
    assert (out.intent, out.dish_name, out.quantity) == ("order", "Garlic Naan", 3)


def test_tc37_json_fallback_when_structured_output_unsupported(menu_path):
    # Free models without structured-output support: the parser retries asking for plain JSON.
    reply = 'Sure! {"intent": "order", "dish_name": "Masala Dosa", "quantity": 2, "multiple_dishes": false}'
    client = FakeOpenAI(error=RuntimeError("response_format not supported"), json_text=reply)
    out = LLMOrderParser(Menu(menu_path), model="openrouter/free", client=client).extract_order("2 dosa")
    assert (out.intent, out.dish_name, out.quantity) == ("order", "Masala Dosa", 2)
    assert "JSON schema" in client.create_calls[0]["messages"][0]["content"]


@pytest.mark.parametrize(
    "provider,env,expected",
    [
        ("openrouter", {"OPENROUTER_API_KEY": "k"}, "FallbackOrderParser"),
        ("openrouter", {}, "RuleBasedOrderParser"),
        ("openai", {"OPENAI_API_KEY": "k"}, "FallbackOrderParser"),
        ("rule", {"OPENROUTER_API_KEY": "k"}, "RuleBasedOrderParser"),
    ],
)
def test_tc38_provider_selection(menu_path, monkeypatch, provider, env, expected):
    for k in ("OPENROUTER_API_KEY", "OPENAI_API_KEY", "OPENROUTER_MODEL"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    settings = Settings(menu_path=menu_path, llm_provider=provider)
    parser = build_parser(Menu(menu_path), settings)
    assert type(parser).__name__ == expected
    if provider == "openrouter" and env:
        assert parser.primary.model == "openrouter/free"
        assert str(parser.primary.client.base_url).startswith("https://openrouter.ai/api/v1")
