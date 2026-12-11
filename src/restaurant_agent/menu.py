"""Menu store backed by a JSON file (no database)."""

from __future__ import annotations

import json
import re
import threading
from difflib import SequenceMatcher
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class MenuItem:
    id: str
    name: str
    category: str
    price: float
    available_qty: int
    veg: bool = True
    description: str = ""
    aliases: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


_DIET_WORDS = {
    "nonveg": {"nonveg", "nonvegetarian", "meat", "meats", "non"},
    "egg": {"egg", "eggs", "eggitarian", "eggetarian", "eggiterian", "ovo"},
    "veg": {"veg", "vegetarian", "veggie", "veggies", "vegetarians"},
}
_DIET_LABELS = {"nonveg": "non-vegetarian", "egg": "eggitarian", "veg": "vegetarian"}
# Words that can sit around a diet word without making it an order or a different question.
_DIET_FILLER = {
    "i", "im", "am", "m", "a", "an", "the", "only", "pure", "food", "foods", "dish", "dishes", "item", "items",
    "option", "options", "menu", "please", "pls", "show", "me", "something", "anything", "what", "do", "you",
    "have", "any", "some", "for", "list", "of", "your", "is", "are", "there", "want", "like", "would", "id",
    "give", "suggest", "recommend", "available", "choices", "stuff",
}


_HUNGER_WORDS = {"hungry", "hungrey", "hungy", "starving", "starved", "famished", "feed", "peckish", "craving", "cravings"}
_HUNGER_FILLER = {
    "i", "im", "m", "am", "so", "very", "really", "too", "super", "soo", "sooo", "me", "please", "pls", "now",
    "kinda", "bit", "a", "little", "getting", "feeling", "we", "are", "re", "us", "something", "mate", "bro",
    "man", "yaar", "oh", "ah", "hey", "hi", "hello",
}
_GREETING_WORDS = {
    "hi", "hii", "hiii", "hello", "helo", "hey", "heya", "hiya", "yo", "sup", "namaste", "hola", "greetings",
    "howdy", "morning", "afternoon", "evening",
}
_GREETING_FILLER = {
    "octivia", "there", "good", "how", "are", "you", "doing", "u", "r", "whats", "what", "s", "up", "is", "it",
    "going", "mate", "bro", "buddy", "friend", "team", "all", "everyone", "again", "and", "oh", "ji", "dear",
}


def is_greeting(text: str) -> bool:
    """'Hey Octivia', 'hi there', 'good morning', 'hello, how are you?': a greeting with no request."""
    words = set(normalize(text).split())
    return bool(words & _GREETING_WORDS) and words <= _GREETING_WORDS | _GREETING_FILLER


_MENU_WORDS = {
    "menu", "menus", "menucard", "card", "show", "me", "us", "the", "your", "ur", "full", "whole", "complete",
    "entire", "see", "view", "list", "please", "pls", "plz", "what", "whats", "s", "is", "on", "in", "dishes",
    "items", "food", "options", "all", "can", "could", "i", "we", "display", "give", "open", "today", "todays",
    "let", "check", "a", "get", "send", "share", "have", "look", "at", "octivia", "hey", "hi", "hello", "for",
}
MENU_REPLY = "Here's our menu! Tap any dish to order it and I'll ask how many."

_DIET_SPELLINGS = [
    # "non veg", "no n veg", "n veg", "non-vegetarian", "nonveg", "non vegeterian" -> nonveg
    (re.compile(r"\b(?:non|no\s*n|n)\s*veg(?:etarian|eterian|itarian|etarain|etrian|gie|gies)?s?\b"), "nonveg"),
    # "vegeterian", "vegitarian", "vegetarain" -> vegetarian
    (re.compile(r"\bveg(?:eterian|itarian|etarain|etrian|iterian|etarians)\b"), "vegetarian"),
    # "eggetarian", "eggiterian", "egg tarian" -> eggitarian
    (re.compile(r"\begg\s*(?:itarian|etarian|iterian|eterian|tarian)s?\b"), "eggitarian"),
]


def diet_text(text: str) -> str:
    """Normalized text with diet words in one spelling ('No n veg' -> 'nonveg', 'vegeterian' -> 'vegetarian')."""
    t = normalize(text)
    for pattern, canon in _DIET_SPELLINGS:
        t = pattern.sub(canon, t)
    return t


HUNGER_REPLY = "Okay mate, let me help you here with our menu! Tap any dish to order it and I'll ask how many."


def normalize(text: str) -> str:
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _singular(text: str) -> str:
    words = []
    for w in text.split():
        if len(w) > 3 and w.endswith("es") and w[:-2].endswith(("ch", "sh", "x")):
            w = w[:-2]
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        words.append(w)
    return " ".join(words)


# ---------------------------------------------------------------------- fuzzy matching
FUZZY_WORD_MIN = 0.8   # one typo in a 5-letter word ("dosaa", "biriyani", "margarita")
FUZZY_DISH_MIN = 0.82  # average word similarity across the words of a dish name
_FUZZY_SKIP = {
    "a", "an", "the", "and", "n", "of", "with", "some", "please", "pls", "plate", "plates", "x", "i", "me",
    "want", "would", "like", "order", "get", "give", "have", "can", "could", "do", "you", "any", "is",
    "are", "there", "for", "to", "my", "one", "two", "three", "four", "five", "menu", "veg",
}


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def _content_words(text: str) -> list[str]:
    return [w for w in _singular(normalize(text)).split() if len(w) >= 3 and w not in _FUZZY_SKIP and not w.isdigit()]


class Menu:
    """Loads the menu from JSON, looks dishes up, and tracks stock in memory.

    Stock is consumed only when a dish is cooked successfully. Writing the reduced stock
    back to the JSON file is optional (``persist=True``) so development runs don't drain
    the menu file.
    """

    def __init__(self, path: Path | str, persist: bool = False):
        self.path = Path(path)
        self.persist = persist
        self._lock = threading.RLock()
        raw = json.loads(self.path.read_text())
        self.restaurant: str = raw.get("restaurant", "")
        self.currency: str = raw.get("currency", "")
        self._items: dict[str, MenuItem] = {}
        for entry in raw["items"]:
            item = MenuItem(**entry)
            self._items[item.id] = item

    # ---- reads -------------------------------------------------------------
    def items(self) -> list[MenuItem]:
        with self._lock:
            return list(self._items.values())

    def names(self) -> list[str]:
        return [i.name for i in self.items()]

    def get(self, item_id: str) -> MenuItem | None:
        return self._items.get(item_id)

    def find(self, dish_name: str | None) -> MenuItem | None:
        """Match a dish name to a menu item: exact name or alias, then plural-insensitive,
        then a unique substring match."""
        if not dish_name:
            return None
        query = normalize(dish_name)
        if not query:
            return None
        q_single = _singular(query)
        items = self.items()

        def keys(item: MenuItem) -> list[str]:
            return [normalize(item.name), *(normalize(a) for a in item.aliases)]

        for item in items:
            if query in keys(item):
                return item
        for item in items:
            if q_single in [_singular(k) for k in keys(item)]:
                return item
        # Substring match on full names only, and only if it is unambiguous.
        hits = [
            item
            for item in items
            if q_single in _singular(normalize(item.name)) or _singular(normalize(item.name)) in q_single
        ]
        if len(hits) == 1:
            return hits[0]
        return self.fuzzy_find(dish_name)

    # ---- fuzzy matching ------------------------------------------------------
    def _item_words(self, item: MenuItem) -> set[str]:
        return {w for k in [item.name, *item.aliases] for w in _singular(normalize(k)).split()}

    def fuzzy_find(self, dish_name: str) -> MenuItem | None:
        """Typo-tolerant match ('chiken biriyani', 'margarita', 'gulab jamon'). Every word the
        customer typed must closely match a word of the same dish, and the best dish must be a
        clear winner, so 'chicken' alone (three dishes) or 'tacos' (none) match nothing."""
        words = _content_words(dish_name)
        if not words:
            return None
        scored: list[tuple[float, MenuItem]] = []
        for item in self.items():
            vocab = self._item_words(item)
            best = [max(similarity(w, v) for v in vocab) for w in words]
            if min(best) >= FUZZY_WORD_MIN and sum(best) / len(best) >= FUZZY_DISH_MIN:
                scored.append((sum(best) / len(best), item))
        scored.sort(key=lambda s: s[0], reverse=True)
        if not scored or (len(scored) > 1 and scored[0][0] - scored[1][0] < 0.03):
            return None
        return scored[0][1]

    def fuzzy_items(self, text: str) -> list[MenuItem]:
        """Dishes a free-text message mentions with typos ('do you have biriyani?'). A word counts
        only if it closely matches a word that belongs to a single dish."""
        owners: dict[str, list[MenuItem]] = {}
        for item in self.items():
            for v in self._item_words(item):
                owners.setdefault(v, []).append(item)
        hits: list[MenuItem] = []
        for w in _content_words(text):
            if len(w) < 4:
                continue
            matches = {id(i): i for v, items in owners.items() if similarity(w, v) >= FUZZY_WORD_MIN for i in items}
            if len(matches) == 1:
                item = next(iter(matches.values()))
                if item not in hits:
                    hits.append(item)
        return hits

    # ---- menu questions ----------------------------------------------------
    def _price(self, value: float) -> str:
        symbol = "₹" if self.currency == "INR" else f"{self.currency} "
        return f"{symbol}{value:g}"

    def _stock_text(self, item: MenuItem) -> str:
        if item.available_qty == 0:
            return "sold out right now"
        if item.available_qty <= 3:
            return f"only {item.available_qty} left"
        return f"{item.available_qty} available"

    def describe(self) -> str:
        """One line per dish with live price/stock: grounding for the LLM."""
        return "\n".join(
            f"- {i.name} | {i.category} | {self._price(i.price)} | {'veg' if i.veg else 'non-veg'} | "
            f"stock: {i.available_qty} | {i.description}"
            for i in self.items()
        )

    def related_items(self, text: str) -> list[MenuItem]:
        """Dishes a question is about: by name, alias or category word ('pizzas' -> all pizzas)."""
        words = set(_singular(normalize(text)).split())
        padded = f" {_singular(normalize(text))} "
        hits: list[MenuItem] = []
        for item in self.items():
            keys = [item.name, *item.aliases]
            by_key = any(f" {_singular(normalize(k))} " in padded for k in keys)
            by_category = bool(words & set(_singular(normalize(item.category)).split()))
            if by_key or by_category:
                hits.append(item)
        return hits or self.fuzzy_items(text)  # typos: "do you have biriyani?"

    # ------------------------------------------------------------------ diet filters
    @staticmethod
    def diet_of(text: str) -> str | None:
        """'nonveg', 'egg' or 'veg' if the text names a diet. Non-veg is checked first because
        'non veg' also contains 'veg'."""
        t = f" {diet_text(text)} "
        if any(f" {w} " in t for w in _DIET_WORDS["nonveg"]):
            return "nonveg"
        if any(f" {w} " in t for w in _DIET_WORDS["egg"]):
            return "egg"
        if any(f" {w} " in t for w in _DIET_WORDS["veg"]):
            return "veg"
        return None

    def diet_items(self, diet: str, among: list[MenuItem] | None = None) -> list[MenuItem]:
        items = among or self.items()
        if diet == "nonveg":
            return [i for i in items if not i.veg]
        if diet == "egg":  # eggitarians eat egg dishes and vegetarian dishes
            has_egg = lambda i: " egg" in f" {normalize(' '.join([i.name, i.description, *i.aliases]))}"  # noqa: E731
            return sorted((i for i in items if i.veg or has_egg(i)), key=lambda i: not has_egg(i))
        return [i for i in items if i.veg]

    def diet_request(self, text: str) -> str | None:
        """The diet if the message is just a diet preference ('veg', 'non-vegetarian food',
        'eggitarian options'), else None."""
        diet = self.diet_of(text)
        if not diet:
            return None
        vocab = set().union(*_DIET_WORDS.values()) | _DIET_FILLER | {"non"}
        return diet if set(diet_text(text).split()) <= vocab else None

    @staticmethod
    def menu_request(text: str) -> bool:
        """'menu', 'show me the menu', 'what's on the menu?', 'full menu please': asks for the whole menu.
        Typos of 'menu' ('menue', 'mnu', 'meun') count too."""
        words = {"menu" if w == "mnu" or (len(w) >= 4 and similarity(w, "menu") >= 0.75) else w for w in normalize(text).split()}
        return bool(words & {"menu", "menus", "menucard"}) and words <= _MENU_WORDS

    @staticmethod
    def hunger_request(text: str) -> bool:
        """'I'm hungry', 'so hungry', 'starving', 'feed me': the user wants food but named nothing."""
        words = set(normalize(text).split())
        return bool(words & _HUNGER_WORDS) and words <= _HUNGER_WORDS | _HUNGER_FILLER

    def diet_answer(self, diet: str, items: list[MenuItem]) -> str:
        label = _DIET_LABELS[diet]
        if not items:
            return f"Sorry, we don't have any {label} dishes on the menu right now."
        if diet == "egg" and not any(" egg" in f" {normalize(i.name + ' ' + i.description)}" for i in items):
            opener = "We don't have egg dishes right now, but here are our vegetarian dishes:"
        else:
            opener = f"Here are our {label} dishes:"
        lines = [f"• {i.name}: {self._price(i.price)}, {self._stock_text(i)}" for i in items]
        return f"{opener}\n" + "\n".join(lines) + "\nTap a dish or tell me what you'd like and how many."

    def question_items(self, text: str) -> list[MenuItem]:
        """Dishes a menu question is about (diet filter applied). Empty = no specific match."""
        hits = self.related_items(text)
        diet = self.diet_of(text)
        if diet:
            hits = self.diet_items(diet, hits or None)
        return hits

    def answer_question(self, text: str) -> str:
        """Deterministic answer to a menu question, built only from the menu data."""
        diet = self.diet_of(text)
        if diet and not self.related_items(text):
            return self.diet_answer(diet, self.diet_items(diet))
        hits = self.question_items(text)
        if hits:
            lines = [f"• {i.name}: {self._price(i.price)}, {self._stock_text(i)}" for i in hits]
            opener = "Yes! Here's what we have:" if any(i.available_qty for i in hits) else "We do have these on the menu, but:"
            return f"{opener}\n" + "\n".join(lines) + "\nTap a dish or tell me what you'd like and how many."
        if " menu " in f" {normalize(text)} ":
            return "Here's our menu! Tap any dish to order it and I'll ask how many."
        return "I couldn't find that on our menu. Here's what we serve: tap any dish to order it."

    def to_dict(self) -> dict:
        return {
            "restaurant": self.restaurant,
            "currency": self.currency,
            "items": [i.to_dict() for i in self.items()],
        }

    # ---- writes ------------------------------------------------------------
    def consume(self, item_id: str, qty: int) -> int:
        """Reduce stock after a successful cook. Returns the remaining quantity."""
        with self._lock:
            item = self._items[item_id]
            item.available_qty = max(0, item.available_qty - qty)
            if self.persist:
                self.path.write_text(json.dumps(self.to_dict(), indent=2) + "\n")
            return item.available_qty
