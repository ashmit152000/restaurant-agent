"""Menu store backed by a JSON file (no database)."""

from __future__ import annotations

import json
import re
import threading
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
        return hits[0] if len(hits) == 1 else None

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
        return hits

    def question_items(self, text: str) -> list[MenuItem]:
        """Dishes a menu question is about (veg filter applied). Empty = no specific match."""
        t = f" {normalize(text)} "
        hits = self.related_items(text)
        if " veg " in t or " vegetarian " in t:
            hits = [i for i in (hits or self.items()) if i.veg]
        return hits

    def answer_question(self, text: str) -> str:
        """Deterministic answer to a menu question, built only from the menu data."""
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
