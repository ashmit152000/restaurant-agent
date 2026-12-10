"""LLM layer: turns free text into structured order data and decisions.

`LLMOrderParser` is the real LLM. It talks to any OpenAI-compatible endpoint: OpenRouter
(default, free models) or OpenAI. `RuleBasedOrderParser` is a deterministic offline fallback
used when no API key is configured (and in tests).
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Literal, Protocol

from pydantic import BaseModel, Field

from .config import AGENT_NAME, RESTAURANT_NAME
from .menu import Menu, normalize

logger = logging.getLogger(__name__)

Intent = Literal["order", "menu_question", "end_session", "out_of_scope", "unclear"]
Choice = Literal["accept_partial", "new_order", "end", "menu_question", "unclear"]

_DISHES_DESC = (
    "Only for menu_question: exact menu names of the dishes your answer is about (they are shown as tappable "
    "cards). Empty list if they want the whole menu or nothing matches."
)
_ANSWER_DESC = (
    "Only when the message is a menu question: a short, friendly answer (max ~4 lines) using ONLY the menu "
    "data given (names, prices, veg/non-veg, stock), ending by inviting them to order. null otherwise."
)


class OrderExtraction(BaseModel):
    intent: Intent = Field(description="order = wants food/drink from the restaurant; menu_question = asks about our menu/dishes/prices/availability without ordering; end_session = wants to stop/leave; unclear = too vague or garbled to act on; out_of_scope = anything else")
    dish_name: str | None = Field(description="The single dish requested, mapped to the exact menu name when it matches one, else as the user wrote it. null if none.")
    quantity: int | None = Field(description="Requested quantity. 1 if the user implies a single item (e.g. 'a pizza'). null if unclear.")
    multiple_dishes: bool = Field(description="True if the user asked for more than one different dish in one message.")
    menu_answer: str | None = Field(default=None, description=_ANSWER_DESC)
    dishes: list[str] = Field(default_factory=list, description=_DISHES_DESC)


class DecisionResult(BaseModel):
    choice: Choice
    contains_new_order: bool = Field(description="True only if the reply itself names a new dish to order.")
    menu_answer: str | None = Field(default=None, description=_ANSWER_DESC)
    dishes: list[str] = Field(default_factory=list, description=_DISHES_DESC)


class OrderParser(Protocol):
    def extract_order(self, text: str) -> OrderExtraction: ...

    def classify_decision(self, text: str, allowed: list[str]) -> DecisionResult: ...


# --------------------------------------------------------------------------------------
# Shared fast path for decisions: option ids, numbers and obvious keywords skip the LLM.
# --------------------------------------------------------------------------------------
_END_WORDS = ("end", "stop", "quit", "exit", "cancel", "no thanks", "bye", "leave", "nothing", "done")
_ACCEPT_WORDS = ("accept", "partial", "yes", "ok", "okay", "sure", "fine", "go ahead", "whatever is available", "available quantity", "that's fine")
_NEW_WORDS = ("new order", "something else", "another", "different", "else", "instead", "other")


def quick_decision(text: str, allowed: list[str]) -> Choice | None:
    t = normalize(text)
    if t in allowed:
        return t  # type: ignore[return-value]
    raw = text.strip().lower().replace(" ", "_")
    if raw in allowed:
        return raw  # type: ignore[return-value]
    if t.isdigit() and 1 <= int(t) <= len(allowed):
        return allowed[int(t) - 1]  # type: ignore[return-value]
    return None


def _keyword_decision(text: str, allowed: list[str]) -> Choice:
    t = f" {normalize(text)} "
    if "end" in allowed and any(f" {w} " in t for w in _END_WORDS):
        return "end"
    if "new_order" in allowed and any(f" {w} " in t for w in _NEW_WORDS):
        return "new_order"
    if "accept_partial" in allowed and any(f" {w} " in t for w in _ACCEPT_WORDS):
        return "accept_partial"
    return "unclear"


# --------------------------------------------------------------------------------------
# OpenAI implementation
# --------------------------------------------------------------------------------------
class LLMOrderParser:
    """LLM parser for any OpenAI-compatible API (OpenRouter or OpenAI).

    Tries native structured output first. Free models don't all support it reliably, so on
    any failure it retries once asking for plain JSON and validates that with pydantic.
    """

    def __init__(self, menu: Menu, model: str, client=None, extra_body: dict | None = None):
        if client is None:
            from openai import OpenAI

            client = OpenAI()
        self.client = client
        self.model = model
        self.menu = menu
        self.extra_body = extra_body or {}

    def _parse(self, system: str, user: str, schema: type[BaseModel]):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        try:
            completion = self.client.chat.completions.parse(
                model=self.model,
                messages=messages,
                response_format=schema,
                temperature=0,
                extra_body=self.extra_body,
            )
            parsed = completion.choices[0].message.parsed
            if parsed is not None:
                return parsed
            logger.warning("Structured output was empty; retrying with plain JSON")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Structured output failed (%s); retrying with plain JSON", exc)
        return self._parse_json(system, user, schema)

    def _parse_json(self, system: str, user: str, schema: type[BaseModel]):
        instructions = (
            f"{system}\n\nRespond with ONLY a JSON object (no prose, no code fences) that matches "
            f"this JSON schema:\n{json.dumps(schema.model_json_schema())}"
        )
        completion = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": instructions}, {"role": "user", "content": user}],
            temperature=0,
        )
        content = completion.choices[0].message.content or ""
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if not match:
            raise ValueError(f"LLM returned no JSON object: {content[:200]!r}")
        return schema.model_validate_json(match.group(0))

    def extract_order(self, text: str) -> OrderExtraction:
        system = (
            f"You are {AGENT_NAME}, the order-taking assistant of the restaurant {RESTAURANT_NAME}. "
            "You are NOT a general-purpose assistant. Classify the customer's message and extract their order.\n"
            "- intent=order: the customer wants to order food or drink (any dish, even one not on our menu). "
            "'Can I get a pizza?' is an order. If they ask AND order in one message, it is an order. "
            "A food or drink name on its own or with a quantity is an order EVEN IF we don't serve it "
            "('2 tacos', 'ramen', 'pasta carbonara'): never mark a dish as out_of_scope; the app tells the "
            "customer it isn't on the menu.\n"
            "- intent=menu_question: a question about OUR restaurant's food without ordering yet: is a dish available "
            "('do you have pizzas?'), prices, what's on the menu, veg options, ingredients, recommendations. "
            "Also write menu_answer and dishes for it. 'Show me your menu' is a menu_question: set dishes=[] and keep "
            "menu_answer to one short sentence such as \"Here's our menu! Tap any dish to order it.\" (the app shows the "
            "dishes as tappable cards below your message; never say 'above').\n"
            "- intent=end_session: the customer wants to stop, leave or cancel ordering.\n"
            "- intent=out_of_scope: anything that is not about our dishes or placing an order. That includes general "
            "knowledge, coding, weather, chit-chat AND questions about the restaurant itself (who founded or owns it, its "
            "history, staff, location, opening hours).\n"
            "- intent=unclear: the message is food-related or might be, but too vague, garbled or ambiguous to act on "
            "('something', 'food', 'hmm', 'idk', 'asdfgh', 'the usual'). Do not guess a dish for these.\n"
            "When exactly one dish is relevant, do NOT end menu_answer with a question: the app asks whether they want "
            "to order it.\n"
            "Only ONE dish per order is supported; set multiple_dishes=true if they ask for several different dishes.\n"
            "If the dish matches a menu item (allowing typos, plurals, synonyms), return the exact menu name. "
            "Otherwise return the dish as the customer wrote it.\n"
            "Quantity: an integer; 'a'/'an'/'one' = 1; null if impossible to tell.\n"
            f"Menu (name | category | price | veg | stock | description), stock 0 means sold out:\n{self.menu.describe()}"
        )
        return self._parse(system, text, OrderExtraction)

    def classify_decision(self, text: str, allowed: list[str]) -> DecisionResult:
        quick = quick_decision(text, allowed)
        if quick:
            return DecisionResult(choice=quick, contains_new_order=False)
        meanings = {
            "accept_partial": "accept the order with the smaller quantity that is available",
            "new_order": "place a new order for something else",
            "end": "end the session / stop ordering",
        }
        system = (
            f"You are {AGENT_NAME} at {RESTAURANT_NAME}. The customer was asked to choose one of these options:\n"
            + "\n".join(f"- {a}: {meanings[a]}" for a in allowed)
            + "\nReturn the option they chose, or 'unclear' if you cannot tell. "
            "If the reply directly names a new dish to order (e.g. 'give me 2 dosas instead'), choose new_order "
            "and set contains_new_order=true. If instead they ask a question about our menu (e.g. 'what else do you "
            "have?', 'do you have pizza?', 'show me the menu'), choose menu_question and write menu_answer and dishes "
            "(dishes=[] and a one-sentence answer like \"Here's our menu! Tap any dish to order it.\" when they want the "
            "whole menu: the app shows the dishes as tappable cards below your message).\n"
            f"Menu (name | category | price | veg | stock | description), stock 0 means sold out:\n{self.menu.describe()}"
        )
        result = self._parse(system, text, DecisionResult)
        if result.choice not in (*allowed, "menu_question", "unclear"):
            return DecisionResult(choice="unclear", contains_new_order=False)
        return result


# --------------------------------------------------------------------------------------
# Rule-based implementation (offline fallback, deterministic for tests)
# --------------------------------------------------------------------------------------
_NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "dozen": 12,
}
_FOOD_WORDS = (
    "order", "want", "like", "give", "get", "bring", "hungry", "eat", "food", "dish", "plate",
    "serve", "have", "craving", "please", "portion", "plates",
)
_STOP_WORDS = {
    "i", "id", "would", "like", "want", "to", "order", "please", "can", "could", "get", "me", "give",
    "some", "of", "the", "for", "a", "an", "plate", "plates", "portion", "portions", "x", "and",
    "bring", "have", "may", "us", "we", "need", "just", "pls", "kindly", "serve",
    "m", "s", "ll", "re", "ve", "d",  # contraction fragments ("i m", "i ll")
}


# A question counts as a menu question only if it is also about food.
_ASKING = (
    "do you", "does", "is there", "are there", "what", "which", "how much", "any ", "have you",
    "is the", "are the", "can you recommend", "show me", "tell me", "got any",
)
_AVAILABILITY_ASKS = ("do you have", "have you got", "got any", "is there", "are there", "do you serve", "do you sell")
_FOOD_TOPIC_WORDS = (
    "menu", "price", "prices", "cost", "recommend", "recommendation", "veg", "vegetarian", "special",
    "food", "dish", "dishes", "eat", "drink", "drinks", "dessert", "desserts", "spicy", "available",
)
# Messages made only of these words are too vague to act on.
_VAGUE = {
    "something", "anything", "food", "stuff", "idk", "dunno", "hmm", "hm", "hmmm", "whatever", "um", "umm",
    "uh", "eat", "hungry", "dish", "item", "thing", "things", "usual", "im", "am", "very", "so", "really",
    "good", "nice", "tasty", "random", "surprise",
}


def _gibberish(word: str) -> bool:
    """Keyboard mash such as 'asdfgh' or 'qwrtz': no vowels, a long consonant run, a keyboard-row
    sequence, or one letter repeated."""
    return (
        (len(word) >= 4 and not re.search(r"[aeiouy]", word))
        or bool(re.search(r"[^aeiouy\d]{5,}", word))
        or any(seq in word for seq in ("asdf", "sdfg", "dfgh", "qwer", "wert", "zxcv", "hjkl", "jkl"))
        or (len(word) >= 3 and len(set(word)) == 1)
    )


# Words that mean a short message is chit-chat or a request, not the name of a dish.
_NOT_A_DISH = {
    "hi", "hello", "hey", "hii", "yo", "thanks", "thank", "thx", "ok", "okay", "yes", "yeah", "no", "nope",
    "sure", "help", "who", "what", "why", "how", "when", "where", "is", "are", "you", "your", "tell", "joke",
    "weather", "news", "time", "date", "today", "sing", "write", "code", "story", "poem", "good", "morning",
    "evening", "night", "bot", "ai", "test", "testing", "menu", "nothing", "something", "anything",
}
_ORDER_PHRASES = ("can i get", "can i have", "could i get", "could i have", "i want", "i d like", "i would like", "give me", "i ll take", "i ll have", "order", "get me")


def _looks_like_question(text: str, menu: Menu) -> bool:
    t = normalize(text)
    padded = f" {t} "
    if any(f" {o} " in padded for o in _ORDER_PHRASES) or re.search(r"\b\d+\b", t):
        return False
    asking = "?" in text or t.startswith(_ASKING)
    about_food = (
        bool(menu.related_items(text))
        or any(f" {w} " in padded for w in _FOOD_TOPIC_WORDS)
        or t.startswith(_AVAILABILITY_ASKS)
        or any(p in padded for p in (" you have ", " you got ", " you serve "))
    )
    return asking and about_food


class RuleBasedOrderParser:
    """Keyword/regex parser. Good enough for demos and tests; the OpenAI parser is the real thing."""

    def __init__(self, menu: Menu):
        self.menu = menu

    def _quantity(self, text: str) -> int | None:
        m = re.search(r"\b(\d+)\b", text)
        if m:
            return int(m.group(1))
        for word in normalize(text).split():
            if word in _NUMBER_WORDS:
                return _NUMBER_WORDS[word]
        return None

    def _menu_hits(self, text: str) -> list[str]:
        t = f" {normalize(text)} "
        best: dict[str, str] = {}  # menu name -> longest key that matched in the text
        for item in self.menu.items():
            for k in [item.name, *item.aliases]:
                nk = normalize(k)
                if any(f" {nk}{suffix} " in t for suffix in ("", "s", "es")):
                    if len(nk) > len(best.get(item.name, "")):
                        best[item.name] = nk
        # "farmhouse pizza" also contains "pizza" (a Margherita alias): drop matches that are
        # just part of a longer match.
        hits: list[str] = []
        for name in sorted(best, key=lambda n: len(best[n]), reverse=True):
            if not any(best[name] in best[h] for h in hits):
                hits.append(name)
        return hits

    def extract_order(self, text: str) -> OrderExtraction:
        t = f" {normalize(text)} "
        if any(f" {w} " in t for w in ("bye", "quit", "exit", "end session", "stop", "cancel", "nothing")) and not self._menu_hits(text):
            return OrderExtraction(intent="end_session", dish_name=None, quantity=None, multiple_dishes=False)
        if _looks_like_question(text, self.menu):
            return OrderExtraction(
                intent="menu_question", dish_name=None, quantity=None, multiple_dishes=False,
                menu_answer=self.menu.answer_question(text),
                dishes=[i.name for i in self.menu.question_items(text)],
            )
        hits = self._menu_hits(text)
        qty = self._quantity(text)
        if hits:
            return OrderExtraction(intent="order", dish_name=hits[0], quantity=qty or 1, multiple_dishes=len(hits) > 1)
        leftovers = [w for w in normalize(text).split() if w not in _STOP_WORDS and not w.isdigit() and w not in _NUMBER_WORDS]
        # "something", "I'm hungry", "asdfgh": too vague to act on, so ask the user to be more specific.
        if leftovers and (all(w in _VAGUE for w in leftovers) or any(_gibberish(w) for w in leftovers)):
            return OrderExtraction(intent="unclear", dish_name=None, quantity=None, multiple_dishes=False)
        if any(f" {w} " in t for w in _FOOD_WORDS):
            dish = " ".join(leftovers) or None
            return OrderExtraction(intent="order", dish_name=dish, quantity=qty or (1 if dish else None), multiple_dishes=False)
        # A dish we don't serve ("2 tacos", "ramen") is still an order: order_confirm explains it isn't on the menu.
        looks_like_dish = (
            "?" not in text
            and 0 < len(leftovers) <= (4 if qty else 2)
            and not any(w in _NOT_A_DISH for w in leftovers)
        )
        if looks_like_dish:
            return OrderExtraction(intent="order", dish_name=" ".join(leftovers), quantity=qty or 1, multiple_dishes=False)
        return OrderExtraction(intent="out_of_scope", dish_name=None, quantity=None, multiple_dishes=False)

    def classify_decision(self, text: str, allowed: list[str]) -> DecisionResult:
        quick = quick_decision(text, allowed)
        if quick:
            return DecisionResult(choice=quick, contains_new_order=False)
        if _looks_like_question(text, self.menu):
            return DecisionResult(
                choice="menu_question", contains_new_order=False,
                menu_answer=self.menu.answer_question(text),
                dishes=[i.name for i in self.menu.question_items(text)],
            )
        hits = self._menu_hits(text)
        choice = _keyword_decision(text, allowed)
        if hits and "new_order" in allowed and choice in ("unclear", "new_order"):
            return DecisionResult(choice="new_order", contains_new_order=True)
        return DecisionResult(choice=choice, contains_new_order=False)


class FallbackOrderParser:
    """Uses the LLM, and drops to the rule-based parser if the LLM call errors."""

    def __init__(self, primary: OrderParser, fallback: OrderParser):
        self.primary = primary
        self.fallback = fallback

    def extract_order(self, text: str) -> OrderExtraction:
        try:
            return self.primary.extract_order(text)
        except Exception:  # noqa: BLE001
            logger.exception("LLM extract_order failed; using rule-based fallback")
            return self.fallback.extract_order(text)

    def classify_decision(self, text: str, allowed: list[str]) -> DecisionResult:
        try:
            return self.primary.classify_decision(text, allowed)
        except Exception:  # noqa: BLE001
            logger.exception("LLM classify_decision failed; using rule-based fallback")
            return self.fallback.classify_decision(text, allowed)


# Kept so older imports keep working.
OpenAIOrderParser = LLMOrderParser


def build_parser(menu: Menu, settings) -> OrderParser:
    """Pick the parser from settings: openrouter (default), openai, or rule."""
    from openai import OpenAI

    rule = RuleBasedOrderParser(menu)
    provider = settings.llm_provider
    if provider == "rule":
        return rule

    if provider == "openrouter":
        key_name = "OPENROUTER_API_KEY"
        make_client = lambda key: OpenAI(api_key=key, base_url=settings.openrouter_base_url)  # noqa: E731
        # Only route to providers that support every parameter we send (structured output).
        extra_body = {"provider": {"require_parameters": True}}
    elif provider == "openai":
        key_name = "OPENAI_API_KEY"
        make_client = lambda key: OpenAI(api_key=key)  # noqa: E731
        extra_body = {}
    else:
        raise ValueError(f"Unknown LLM_PROVIDER {provider!r}: use openrouter, openai or rule")

    key = os.getenv(key_name)
    if not key:
        logger.warning("%s is not set: using the offline rule-based parser instead of the LLM.", key_name)
        return rule
    llm = LLMOrderParser(menu, settings.llm_model, client=make_client(key), extra_body=extra_body)
    return FallbackOrderParser(llm, rule)
