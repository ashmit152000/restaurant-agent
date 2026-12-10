"""Session layer between the HTTP API and the LangGraph graph.

One session = one LangGraph thread (thread_id = session_id). Each user message resumes the
paused graph; the result of a turn is everything the agent said plus the new state.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.types import Command

from .chance import Chance, make_chance
from .config import Settings, get_settings
from .graph import Deps, build_graph
from .llm import OrderParser, build_parser
from .menu import Menu


class SessionNotFound(KeyError):
    pass


class SessionEnded(RuntimeError):
    pass


@dataclass
class _Session:
    id: str
    created_at: datetime
    lock: threading.Lock = field(default_factory=threading.Lock)


class OrderService:
    def __init__(
        self,
        settings: Settings | None = None,
        menu: Menu | None = None,
        parser: OrderParser | None = None,
        cook_chance: Chance | None = None,
        serve_chance: Chance | None = None,
    ):
        self.settings = settings or get_settings()
        self.menu = menu or Menu(self.settings.menu_path, persist=self.settings.persist_stock)
        self.parser = parser or build_parser(self.menu, self.settings)
        deps = Deps(
            menu=self.menu,
            parser=self.parser,
            cook_chance=cook_chance or make_chance(self.settings.cook_success_rate),
            serve_chance=serve_chance or make_chance(self.settings.serve_success_rate),
            settings=self.settings,
        )
        self.graph = build_graph(deps)
        self._sessions: dict[str, _Session] = {}
        self._registry_lock = threading.Lock()

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _config(session_id: str) -> dict:
        return {"configurable": {"thread_id": session_id}}

    def _get(self, session_id: str) -> _Session:
        try:
            return self._sessions[session_id]
        except KeyError:
            raise SessionNotFound(session_id) from None

    def _values(self, session_id: str) -> dict[str, Any]:
        return self.graph.get_state(self._config(session_id)).values

    def _pending_interrupt(self, session_id: str) -> dict | None:
        snap = self.graph.get_state(self._config(session_id))
        for task in snap.tasks:
            for intr in task.interrupts:
                return intr.value
        return None

    def _run(self, session_id: str, payload: Any) -> dict:
        before = len(self._values(session_id).get("messages", []))
        self.graph.invoke(payload, self._config(session_id))
        return self._turn(session_id, before)

    def _turn(self, session_id: str, msg_offset: int) -> dict:
        values = self._values(session_id)
        new = values.get("messages", [])[msg_offset:]
        replies = [m.content for m in new if isinstance(m, AIMessage)]
        pending = self._pending_interrupt(session_id)
        return {
            "session_id": session_id,
            "reply": "\n\n".join(replies),
            "replies": replies,
            "status": values.get("status"),
            "awaiting_input": pending["type"] if pending else None,
            "options": (pending or {}).get("options", []) if pending else [],
            "order": self._order_view(values),
            "menu_items": (values.get("menu_cards") or []) if pending else [],
            "quantity_prompt": values.get("quantity_prompt") if pending else None,
            "session_ended": bool(values.get("session_ended")) or pending is None,
            "redirect_to_home": bool(values.get("redirect_to_home")),
        }

    @staticmethod
    def _order_view(values: dict) -> dict | None:
        details = values.get("order_details") or {}
        if not values.get("dish_name") and not details:
            return None
        return {
            "dish_name": values.get("dish_name") or details.get("dish_name"),
            "required_qty": values.get("required_qty"),
            "available_qty": values.get("available_qty"),
            "unit_price": details.get("unit_price"),
            "total_price": details.get("total_price"),
            "menu_item_id": details.get("menu_item_id"),
        }

    # ------------------------------------------------------------------ public API
    def start_session(self, message: str | None = None) -> dict:
        session_id = uuid.uuid4().hex
        session = _Session(id=session_id, created_at=datetime.now(UTC))
        with self._registry_lock:
            self._sessions[session_id] = session
        with session.lock:
            turn = self._run(session_id, {"messages": []})
        if message:
            follow = self.send_message(session_id, message)
            follow["replies"] = turn["replies"] + follow["replies"]
            follow["reply"] = "\n\n".join(follow["replies"])
            return follow
        return turn

    def send_message(self, session_id: str, message: str) -> dict:
        session = self._get(session_id)
        with session.lock:
            if self._pending_interrupt(session_id) is None:
                raise SessionEnded(session_id)
            return self._run(session_id, Command(resume=message))

    def get_session(self, session_id: str) -> dict:
        session = self._get(session_id)
        values = self._values(session_id)
        pending = self._pending_interrupt(session_id)
        history = []
        for m in values.get("messages", []):
            if isinstance(m, HumanMessage):
                history.append({"role": "user", "content": m.content})
            elif isinstance(m, AIMessage):
                history.append({"role": "assistant", "content": m.content})
        return {
            "session_id": session_id,
            "created_at": session.created_at.isoformat(),
            "status": values.get("status"),
            "awaiting_input": pending["type"] if pending else None,
            "options": (pending or {}).get("options", []) if pending else [],
            "order": self._order_view(values),
            "session_ended": bool(values.get("session_ended")) or pending is None,
            "redirect_to_home": bool(values.get("redirect_to_home")),
            "messages": history,
        }

    def debug_session(self, session_id: str) -> dict:
        """Internal view: final_message, counters and the full node event trail."""
        self._get(session_id)
        v = self._values(session_id)
        return {
            "session_id": session_id,
            "status": v.get("status"),
            "final_message": v.get("final_message"),
            "order_failures": v.get("order_failures", 0),
            "cook_failures": v.get("cook_failures", 0),
            "serve_failures": v.get("serve_failures", 0),
            "order_details": v.get("order_details"),
            "events": v.get("events", []),
        }

    def delete_session(self, session_id: str) -> None:
        self._get(session_id)
        with self._registry_lock:
            self._sessions.pop(session_id, None)
        self.graph.checkpointer.delete_thread(session_id)

    def list_sessions(self) -> list[dict]:
        return [
            {"session_id": s.id, "created_at": s.created_at.isoformat(), "status": self._values(s.id).get("status")}
            for s in list(self._sessions.values())
        ]
