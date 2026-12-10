"""Terminal chat loop: the user types orders, OCTIVIA answers."""

from __future__ import annotations

from .config import AGENT_NAME
from .service import OrderService


def main() -> None:
    service = OrderService()
    turn = service.start_session()
    sid = turn["session_id"]
    print(f"{AGENT_NAME}: {turn['reply']}")
    while not turn["session_ended"]:
        try:
            text = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not text:
            continue
        turn = service.send_message(sid, text)
        print(f"\n{AGENT_NAME}: {turn['reply']}")
    print(f"\n[status={turn['status']}]  internal: {service.debug_session(sid)['final_message']}")
    if turn["redirect_to_home"]:
        print("[redirect_to_home] -> back to the first page")
