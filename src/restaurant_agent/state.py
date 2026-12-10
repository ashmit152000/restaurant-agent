"""LangGraph state definition and the status codes every node writes."""

from __future__ import annotations

import operator
from enum import StrEnum
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class Status(StrEnum):
    """Status codes. Each status belongs to exactly one node, so the status alone tells you
    which node ran last and what happened there."""

    # greet / take_order
    AWAITING_ORDER = "AWAITING_ORDER"

    # extract_order (LLM)
    ORDER_EXTRACTED = "ORDER_EXTRACTED"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    GREETED = "GREETED"  # user said hi; greeted back and waiting for an order
    REQUEST_UNCLEAR = "REQUEST_UNCLEAR"  # too vague to act on; user asked to be more specific
    ORDER_INCOMPLETE = "ORDER_INCOMPLETE"
    QUANTITY_REQUESTED = "QUANTITY_REQUESTED"  # dish picked from the menu cards; asking how many
    # extract_order or await_decision: the user said they want to leave (routes to end_session)
    EXIT_REQUESTED = "EXIT_REQUESTED"
    # extract_order or await_decision: the user asked about the menu; answered, then we wait again
    MENU_INQUIRY = "MENU_INQUIRY"

    # order_confirm
    ORDER_AVAILABLE = "ORDER_AVAILABLE"
    ORDER_PARTIALLY_AVAILABLE = "ORDER_PARTIALLY_AVAILABLE"
    ORDER_NOT_AVAILABLE = "ORDER_NOT_AVAILABLE"
    ORDER_RETRY_LIMIT_REACHED = "ORDER_RETRY_LIMIT_REACHED"

    # await_decision
    PARTIAL_ACCEPTED = "PARTIAL_ACCEPTED"
    NEW_ORDER_REQUESTED = "NEW_ORDER_REQUESTED"
    DECISION_UNCLEAR = "DECISION_UNCLEAR"

    # cook
    COOKED = "COOKED"
    COOK_FAILED = "COOK_FAILED"
    COOK_RETRY_LIMIT_REACHED = "COOK_RETRY_LIMIT_REACHED"

    # serve
    SERVED = "SERVED"
    SERVE_FAILED = "SERVE_FAILED"
    SERVE_RETRY_LIMIT_REACHED = "SERVE_RETRY_LIMIT_REACHED"

    # end_session
    SESSION_ENDED_BY_USER = "SESSION_ENDED_BY_USER"


# Statuses that end the session and send the user back to the first page.
RETRY_LIMIT_STATUSES = {
    Status.ORDER_RETRY_LIMIT_REACHED,
    Status.COOK_RETRY_LIMIT_REACHED,
    Status.SERVE_RETRY_LIMIT_REACHED,
}


class OrderDetails(TypedDict, total=False):
    menu_item_id: str | None
    dish_name: str
    required_qty: int
    original_qty: int
    available_qty: int
    unit_price: float
    total_price: float


class AgentState(TypedDict, total=False):
    # Conversation: both user (Human) and LLM/agent (AI) messages.
    messages: Annotated[list[AnyMessage], add_messages]

    # Order fields from the spec.
    order_details: OrderDetails
    dish_name: str
    required_qty: int
    available_qty: int  # written by order_confirm from the menu; 0 if the dish is not on it
    status: str
    # Internal diagnostics, never shown to the user: node name, status and the issue if any.
    final_message: str

    # Bookkeeping
    user_input: str
    carry_over_order: bool  # the decision reply already contains a new order
    options: list[dict[str, str]]  # choices offered at the current decision point
    menu_cards: list[dict[str, Any]]  # dishes to show as tappable cards this turn
    quantity_prompt: dict[str, Any] | None  # {menu_item_id, dish_name, max_qty, unit_price} for a qty picker
    suggested_dish: str | None  # menu item id offered after a single-dish question ("want to order it?")
    order_failures: int
    cook_failures: int
    serve_failures: int
    session_ended: bool
    redirect_to_home: bool
    # Audit trail of every node that ran: [{"node", "status", "issue"}].
    events: Annotated[list[dict[str, Any]], operator.add]
