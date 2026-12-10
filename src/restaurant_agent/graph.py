"""The LangGraph state machine for OCTIVIA.

    START -> greet -> take_order -> extract_order --(order)--> order_confirm
                         ^              |  (out of scope / incomplete) -> take_order
                         |              |  (user wants to leave)       -> end_session
                         |
    order_confirm: AVAILABLE -> cook | PARTIAL / NOT_AVAILABLE -> await_decision | limit -> terminate
    cook:          COOKED -> serve   | COOK_FAILED  -> await_decision            | limit -> terminate
    serve:         SERVED -> END     | SERVE_FAILED -> await_decision            | limit -> terminate
    await_decision: accept partial -> cook | new order -> take_order/extract_order | end -> end_session

Nodes that need user input (take_order, await_decision) pause with ``interrupt()``. The API
resumes them with ``Command(resume=<user text>)``.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .chance import COOK_FAILURE_REASONS, SERVE_FAILURE_REASONS, Chance, pick_reason
from .config import AGENT_NAME, RESTAURANT_NAME, Settings
from .llm import OrderParser
from .menu import HUNGER_REPLY, MENU_REPLY, Menu, is_greeting, normalize
from .state import AgentState, Status

OPTION_LABELS = {
    "accept_partial": "Order the available quantity",
    "new_order": "Place a new order for something else",
    "end": "End the session",
}


def _options(*ids: str, partial_qty: int | None = None) -> list[dict[str, str]]:
    opts = []
    for i in ids:
        label = OPTION_LABELS[i]
        if i == "accept_partial" and partial_qty is not None:
            label = f"Order the {partial_qty} available instead"
        opts.append({"id": i, "label": label})
    return opts


def _options_text(options: list[dict[str, str]]) -> str:
    return "\n".join(f"  {n}. {o['label']}" for n, o in enumerate(options, 1))


SELECT_DISH_PREFIX = "select_dish:"  # dish tapped on a menu card -> ask how many
ORDER_DISH_PREFIX = "order_dish:"  # order_dish:<id>:<qty> from the quantity picker -> order directly

_AFFIRM = {"yes", "y", "yeah", "yep", "yup", "sure", "ok", "okay", "please", "definitely", "of course", "why not", "go ahead", "yes please", "sure thing"}
_NEGATE = {"no", "nope", "nah", "no thanks", "no thank you", "not now", "maybe later", "later", "not really"}


def _reply_kind(text: str) -> tuple[str | None, int | None]:
    """('yes'|'no'|None, quantity) for a short reply to "want to order it?"."""
    norm = normalize(text)
    num = re.search(r"\b(\d+)\b", norm)
    qty = int(num.group(1)) if num else None
    rest = re.sub(r"\b\d+\b", " ", norm).split()
    if norm in _NEGATE:
        return "no", None
    if norm.isdigit():
        return "yes", qty
    if rest and (" ".join(rest) in _AFFIRM or rest[0] in _AFFIRM) and len(rest) <= 4:
        return "yes", qty
    return None, None


def parse_order_token(text: str) -> tuple[str, int] | None:
    """order_dish:<id>:<qty> -> (id, qty)."""
    if not text.startswith(ORDER_DISH_PREFIX):
        return None
    try:
        item_id, qty = text[len(ORDER_DISH_PREFIX):].split(":")
        return item_id.strip(), int(qty)
    except ValueError:
        return None

# Cleared whenever the user sends new input, so cards/pickers only show on the turn that made them.
_CLEAR_UI = {"menu_cards": [], "quantity_prompt": None}


def _card(item) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "category": item.category,
        "price": item.price,
        "veg": item.veg,
        "available_qty": item.available_qty,
    }


def diagnostic(node: str, status: Status, issue: str | None = None) -> str:
    """Internal final_message: node name, status and the issue (if any). Never shown to users."""
    return f"node={node} | status={status} | issue={issue or 'none'}"


def _record(node: str, status: Status, issue: str | None = None) -> dict:
    return {
        "status": status.value,
        "final_message": diagnostic(node, status, issue),
        "events": [{"node": node, "status": status.value, "issue": issue}],
    }


def _say(text: str) -> AIMessage:
    return AIMessage(content=text, name=AGENT_NAME)


@dataclass
class Deps:
    menu: Menu
    parser: OrderParser
    cook_chance: Chance
    serve_chance: Chance
    settings: Settings
    rng: random.Random | None = None


def build_graph(deps: Deps, checkpointer: BaseCheckpointSaver | None = None):
    menu, parser, s = deps.menu, deps.parser, deps.settings

    # ---------------------------------------------------------------- greet
    def greet(state: AgentState) -> dict:
        return {
            "messages": [
                _say(
                    f"Welcome to {RESTAURANT_NAME}! I'm {AGENT_NAME}, your ordering assistant. "
                    "What would you like to order today? Tell me the dish and how many you'd like."
                )
            ],
            "order_failures": 0,
            "cook_failures": 0,
            "serve_failures": 0,
            "session_ended": False,
            "redirect_to_home": False,
            "options": [],
            **_record("greet", Status.AWAITING_ORDER),
        }

    # ---------------------------------------------------------------- take_order (human input)
    def take_order(state: AgentState) -> dict:
        text = interrupt({"type": "order", "prompt": "What would you like to order?"})
        return {"messages": [HumanMessage(content=text)], "user_input": text, "carry_over_order": False, **_CLEAR_UI}

    def menu_cards_for(text: str, dishes: list[str]) -> list[dict]:
        """Cards for a menu answer: the dishes the LLM named, else the dishes the question
        mentions, else the whole menu."""
        items = [i for i in (menu.find(d) for d in dishes) if i]
        items = list({i.id: i for i in items}.values()) or menu.question_items(text) or menu.items()
        return [_card(i) for i in items]

    def quantity_prompt_for(item) -> dict:
        return {
            "menu_item_id": item.id,
            "dish_name": item.name,
            "max_qty": item.available_qty,
            "unit_price": item.price,
        }

    def quick_menu_answer(text: str) -> tuple[str, list[str], str] | None:
        """Menu answers that need no LLM: (answer, dish names, issue) or None."""
        if menu.menu_request(text):
            return MENU_REPLY, [i.name for i in menu.items()], "asked for the menu"
        if menu.hunger_request(text):
            return HUNGER_REPLY, [i.name for i in menu.items()], "hungry: showed the menu"
        diet = menu.diet_request(text)
        if diet:
            items = menu.diet_items(diet)
            return menu.diet_answer(diet, items), [i.name for i in items], f"diet filter: {diet}"
        return None

    def menu_reply(text: str, answer: str, dishes: list[str], options_text: str = "") -> dict:
        """Answer + cards. If the question is about exactly one dish that's in stock, offer to
        order it right away with a quantity picker."""
        cards = menu_cards_for(text, dishes)
        single = menu.get(cards[0]["id"]) if len(cards) == 1 else None
        if single and single.available_qty > 0:
            ask = f"Would you like to order {single.name}? Pick how many (up to {single.available_qty}), or just say yes."
            body = f"{answer}\n\n{ask}" + (f"\n\nOr choose:\n{options_text}" if options_text else "")
            return {
                "messages": [_say(body)],
                "menu_cards": cards,
                "quantity_prompt": quantity_prompt_for(single),
                "suggested_dish": single.id,
            }
        body = answer + (f"\n\nWhat would you like to do?\n{options_text}" if options_text else "")
        return {"messages": [_say(body)], "menu_cards": cards, "suggested_dish": None}

    # ---------------------------------------------------------------- extract_order (LLM)
    def extract_order(state: AgentState) -> dict:
        node = "extract_order"
        text = state["user_input"].strip()
        pending_dish = state.get("dish_name") if state.get("status") in (Status.ORDER_INCOMPLETE, Status.QUANTITY_REQUESTED) else None

        def ask_quantity(item, intro: str, issue: str) -> dict:
            return {
                "dish_name": item.name,
                "suggested_dish": None,
                "quantity_prompt": quantity_prompt_for(item),
                "messages": [_say(f"{intro} How many {item.name} would you like? We have {item.available_qty} available ({menu._price(item.price)} each).")],
                **_record(node, Status.QUANTITY_REQUESTED, issue),
            }

        # Reply to "Would you like to order it?" after a single-dish question.
        suggested = menu.get(state.get("suggested_dish") or "") if state.get("status") == Status.MENU_INQUIRY else None
        if suggested and not text.startswith((SELECT_DISH_PREFIX, ORDER_DISH_PREFIX)):
            kind, qty_said = _reply_kind(text)
            if kind == "no":
                return {
                    "suggested_dish": None,
                    "messages": [_say("No worries! Ask me about any dish, or tell me what you'd like to order.")],
                    **_record(node, Status.MENU_INQUIRY, f"declined suggested dish {suggested.name}"),
                }
            if kind == "yes" and qty_said:
                text = f"{ORDER_DISH_PREFIX}{suggested.id}:{qty_said}"
            elif kind == "yes":
                text = f"{SELECT_DISH_PREFIX}{suggested.id}"

        # Quantity picked in the UI: order directly, no LLM needed.
        token = parse_order_token(text)
        if token:
            item = menu.get(token[0])
            if item and token[1] >= 1:
                return {
                    "dish_name": item.name,
                    "required_qty": token[1],
                    "available_qty": 0,
                    "suggested_dish": None,
                    "order_details": {"dish_name": item.name, "required_qty": token[1], "original_qty": token[1]},
                    **_record(node, Status.ORDER_EXTRACTED),
                }

        # Dish tapped on a menu card: ask how many, capped at what's in stock.
        if text.startswith(SELECT_DISH_PREFIX):
            item = menu.get(text[len(SELECT_DISH_PREFIX):].strip())
            if item is None:
                return {
                    "messages": [_say("Sorry, I couldn't find that dish. Here's our menu:")],
                    "menu_cards": [_card(i) for i in menu.items()],
                    **_record(node, Status.ORDER_INCOMPLETE, f"unknown menu item in {text!r}"),
                }
            if item.available_qty > 0:
                return ask_quantity(item, "Great choice!", f"{item.name} picked; max {item.available_qty}")
            # Sold out: let order_confirm handle it like any other order.
            text = f"1 {item.name}"

        # "How many?" follow-up: a bare number completes the dish we already have.
        ext = None
        if pending_dish and text.isdigit():
            dish, qty = pending_dish, int(text)
            intent, multiple = "order", False
        else:
            # "veg", "non-vegetarian", "eggitarian options": list the matching dishes (no LLM call needed).
            # "Hey Octivia", "hi there": greet back instead of calling it out of scope.
            if is_greeting(text):
                return {
                    "messages": [
                        _say(
                            f"Hey there! I'm {AGENT_NAME}, your ordering assistant at {RESTAURANT_NAME} "
                            "What would you like to eat today? Tell me a dish and how many, or ask to see the menu."
                        )
                    ],
                    **_record(node, Status.GREETED, f"greeting: {text!r}"),
                }
            # "menu", "I'm hungry", "non veg": answer from the menu directly (no LLM call).
            quick = quick_menu_answer(text)
            if quick:
                answer, dishes, issue = quick
                return {**menu_reply(text, answer, dishes), **_record(node, Status.MENU_INQUIRY, issue)}
            ext = parser.extract_order(text)
            dish, qty, intent, multiple = ext.dish_name, ext.quantity, ext.intent, ext.multiple_dishes
            if intent == "order" and not dish and pending_dish and qty:
                dish = pending_dish  # e.g. "3 please" after "How many?"

        if intent == "end_session":
            return {**_record(node, Status.EXIT_REQUESTED, "user asked to leave at the order prompt")}

        if intent == "menu_question":
            answer = ((ext.menu_answer if ext else None) or "").strip() or menu.answer_question(text)
            return {**menu_reply(text, answer, ext.dishes if ext else []), **_record(node, Status.MENU_INQUIRY, f"menu question: {text!r}")}

        if intent == "out_of_scope":
            return {
                "messages": [
                    _say(
                        f"Sorry, that's out of scope for me. I'm {AGENT_NAME}, the food-ordering assistant for "
                        f"{RESTAURANT_NAME}, not a general-purpose assistant. Tell me a dish and quantity and I'll get it started!"
                    )
                ],
                **_record(node, Status.OUT_OF_SCOPE, f"non-food request: {text!r}"),
            }

        if intent == "unclear":
            return {
                "messages": [
                    _say(
                        "Cannot understand your request, please specify more. Tell me the dish and how many "
                        "(for example \"2 masala dosa\"), or ask about the menu (for example \"veg options\")."
                    )
                ],
                **_record(node, Status.REQUEST_UNCLEAR, f"vague or unclear request: {text!r}"),
            }

        if multiple:
            return {
                "messages": [_say("For now I can take one dish per order. Which single dish would you like, and how many?")],
                **_record(node, Status.ORDER_INCOMPLETE, "more than one dish in one order"),
            }
        if not dish:
            return {
                "messages": [_say("Which dish would you like to order, and how many?")],
                **_record(node, Status.ORDER_INCOMPLETE, "no dish name found"),
            }
        if (qty is None or qty < 1) and menu.find(dish) is None:
            # Not on the menu: say so right away (order_confirm) instead of asking "how many?" first.
            qty = 1
        if qty is None or qty < 1:
            item = menu.find(dish)
            extra = {}
            ask = f"How many {item.name} would you like?"
            if item.available_qty > 0:
                extra["quantity_prompt"] = quantity_prompt_for(item)
                ask = f"How many {item.name} would you like? We have {item.available_qty} available."
            return {
                "dish_name": item.name,
                "messages": [_say(ask)],
                **extra,
                **_record(node, Status.ORDER_INCOMPLETE, f"missing/invalid quantity: {qty}"),
            }

        return {
            "dish_name": dish,
            "required_qty": qty,
            "available_qty": 0,
            "order_details": {"dish_name": dish, "required_qty": qty, "original_qty": qty},
            **_record(node, Status.ORDER_EXTRACTED),
        }

    # ---------------------------------------------------------------- order_confirm
    def order_confirm(state: AgentState) -> dict:
        node = "order_confirm"
        requested, qty = state["dish_name"], state["required_qty"]
        item = menu.find(requested)
        available = item.available_qty if item else 0
        dish = item.name if item else requested
        details = {
            "menu_item_id": item.id if item else None,
            "dish_name": dish,
            "required_qty": qty,
            "original_qty": qty,
            "available_qty": available,
            "unit_price": item.price if item else 0,
            "total_price": (item.price * qty) if item else 0,
        }
        base = {"dish_name": dish, "available_qty": available, "order_details": details}

        if available >= qty:
            return {
                **base,
                "options": [],
                "messages": [_say(f"Great news! {qty} x {dish} is available. Sending your order to the kitchen now...")],
                **_record(node, Status.ORDER_AVAILABLE),
            }

        failures = state.get("order_failures", 0) + 1
        base["order_failures"] = failures
        limit_hit = failures >= s.max_order_retries

        if available > 0:
            issue = f"requested {qty} x {dish}, only {available} in stock (order failure {failures}/{s.max_order_retries})"
            if limit_hit:
                options = _options("accept_partial", "end", partial_qty=available)
                note = " You've reached the maximum number of order attempts, so you can take what's available or end the session."
            else:
                options = _options("accept_partial", "new_order", "end", partial_qty=available)
                note = ""
            return {
                **base,
                "options": options,
                "messages": [
                    _say(
                        f"Your order is partially available: you asked for {qty} x {dish}, but we only have {available} right now.{note}\n"
                        f"What would you like to do?\n{_options_text(options)}"
                    )
                ],
                **_record(node, Status.ORDER_PARTIALLY_AVAILABLE, issue),
            }

        why = "not on the menu" if item is None else "out of stock"
        issue = f"{dish!r} is {why} (order failure {failures}/{s.max_order_retries})"
        if limit_hit:
            return {
                **base,
                "options": [],
                "messages": [_say(f"Sorry, {dish} is {why}.")],
                **_record(node, Status.ORDER_RETRY_LIMIT_REACHED, issue),
            }
        options = _options("new_order", "end")
        return {
            **base,
            "options": options,
            "messages": [
                _say(
                    f"Sorry, {dish} is {why} at the moment. Would you like to order something else?\n{_options_text(options)}"
                )
            ],
            **_record(node, Status.ORDER_NOT_AVAILABLE, issue),
        }

    # ---------------------------------------------------------------- await_decision (human input + LLM)
    def await_decision(state: AgentState) -> dict:
        node = "await_decision"
        options = state.get("options") or _options("new_order", "end")
        text = interrupt({"type": "decision", "options": options})
        allowed = [o["id"] for o in options]
        base = {"messages": [HumanMessage(content=text)], "user_input": text, **_CLEAR_UI}

        # A reply to "want to order it?" after asking about one dish at this decision point.
        routed = text.strip()
        suggested = menu.get(state.get("suggested_dish") or "") if state.get("status") == Status.MENU_INQUIRY else None
        if suggested and "new_order" in allowed and not routed.startswith((SELECT_DISH_PREFIX, ORDER_DISH_PREFIX)):
            kind, qty_said = _reply_kind(routed)
            if kind == "yes":
                routed = f"{ORDER_DISH_PREFIX}{suggested.id}:{qty_said}" if qty_said else f"{SELECT_DISH_PREFIX}{suggested.id}"

        # A dish tapped on a card / picked in the quantity picker counts as "new order" for it.
        if routed.startswith((SELECT_DISH_PREFIX, ORDER_DISH_PREFIX)) and "new_order" in allowed:
            return {
                **base,
                "user_input": routed,
                "dish_name": "", "required_qty": 0, "available_qty": 0, "order_details": {}, "options": [],
                "suggested_dish": None,
                "carry_over_order": True,
                **_record(node, Status.NEW_ORDER_REQUESTED, f"dish picked from the menu: {routed}"),
            }

        # "menu", "non veg", "I'm hungry" at a decision point: show the dishes and repeat the options.
        quick = quick_menu_answer(text) if "new_order" in allowed else None
        if quick:
            answer, dishes, issue = quick
            reply = menu_reply(text, answer, dishes, _options_text(options))
            return {
                **base,
                **reply,
                "messages": [*base["messages"], *reply["messages"]],
                **_record(node, Status.MENU_INQUIRY, f"{issue} (at decision point)"),
            }

        result = parser.classify_decision(text, allowed)

        if result.choice == "accept_partial" and "accept_partial" in allowed:
            qty = state["available_qty"]
            details = dict(state.get("order_details") or {})
            details.update(required_qty=qty, total_price=details.get("unit_price", 0) * qty)
            return {
                **base,
                "required_qty": qty,
                "order_details": details,
                "options": [],
                "messages": [*base["messages"], _say(f"Alright, {qty} x {state['dish_name']} it is! Sending it to the kitchen...")],
                **_record(node, Status.PARTIAL_ACCEPTED, f"quantity reduced from {details.get('original_qty')} to {qty}"),
            }

        if result.choice == "new_order" and "new_order" in allowed:
            reset = {"dish_name": "", "required_qty": 0, "available_qty": 0, "order_details": {}, "options": []}
            msgs = list(base["messages"])
            if not result.contains_new_order:
                msgs.append(_say("Sure! What would you like to order instead? Tell me the dish and quantity."))
            return {
                **base,
                **reset,
                "messages": msgs,
                "carry_over_order": result.contains_new_order,
                **_record(node, Status.NEW_ORDER_REQUESTED),
            }

        if result.choice == "end" and "end" in allowed:
            return {**base, "options": [], **_record(node, Status.EXIT_REQUESTED, "user chose to end the session")}

        if result.choice == "menu_question":
            answer = (result.menu_answer or "").strip() or menu.answer_question(text)
            if "new_order" in allowed:
                reply = menu_reply(text, answer, result.dishes, _options_text(options))
            else:  # partial at the retry limit: no new orders, so no cards
                reply = {"messages": [_say(f"{answer}\n\nWhat would you like to do?\n{_options_text(options)}")]}
            return {
                **base,
                **reply,
                "messages": [*base["messages"], *reply["messages"]],
                **_record(node, Status.MENU_INQUIRY, f"menu question at decision point: {text!r}"),
            }

        return {
            **base,
            "messages": [*base["messages"], _say(f"Sorry, I didn't get that. Please pick one option:\n{_options_text(options)}")],
            **_record(node, Status.DECISION_UNCLEAR, f"could not map reply {text!r} to {allowed}"),
        }

    # ---------------------------------------------------------------- cook
    def cook(state: AgentState) -> dict:
        node = "cook"
        dish, qty = state["dish_name"], state["required_qty"]
        if deps.cook_chance():
            item_id = (state.get("order_details") or {}).get("menu_item_id")
            if item_id:
                menu.consume(item_id, qty)
            return {
                "messages": [_say(f"Your {qty} x {dish} has been cooked! Bringing it to your table...")],
                **_record(node, Status.COOKED),
            }

        reason = pick_reason(COOK_FAILURE_REASONS, deps.rng)
        failures = state.get("cook_failures", 0) + 1
        issue = f"cooking {qty} x {dish} failed: {reason} (cook failure {failures}/{s.max_cook_retries})"
        apology = f"We're really sorry, we couldn't cook your {dish} because {reason}."
        if failures >= s.max_cook_retries:
            return {"cook_failures": failures, "options": [], "messages": [_say(apology)], **_record(node, Status.COOK_RETRY_LIMIT_REACHED, issue)}
        options = _options("new_order", "end")
        return {
            "cook_failures": failures,
            "options": options,
            "messages": [_say(f"{apology} Would you like to place a new order, or end the session?\n{_options_text(options)}")],
            **_record(node, Status.COOK_FAILED, issue),
        }

    # ---------------------------------------------------------------- serve
    def serve(state: AgentState) -> dict:
        node = "serve"
        dish, qty = state["dish_name"], state["required_qty"]
        if deps.serve_chance():
            total = (state.get("order_details") or {}).get("total_price")
            bill = f" Your total is {menu.currency} {total:g}." if total else ""
            return {
                "session_ended": True,
                "options": [],
                "messages": [
                    _say(
                        f"Your {qty} x {dish} has been served. Thank you so much for ordering with {RESTAURANT_NAME}!"
                        f"{bill} We hope every bite makes your day a little brighter. Enjoy your meal!"
                    )
                ],
                **_record(node, Status.SERVED),
            }

        reason = pick_reason(SERVE_FAILURE_REASONS, deps.rng)
        failures = state.get("serve_failures", 0) + 1
        issue = f"serving {qty} x {dish} failed: {reason} (serve failure {failures}/{s.max_serve_retries})"
        apology = f"We sincerely apologise, we couldn't serve your {dish} because {reason}."
        if failures >= s.max_serve_retries:
            return {"serve_failures": failures, "options": [], "messages": [_say(apology)], **_record(node, Status.SERVE_RETRY_LIMIT_REACHED, issue)}
        options = _options("new_order", "end")
        return {
            "serve_failures": failures,
            "options": options,
            "messages": [_say(f"{apology} Would you like to place another order, or end the session?\n{_options_text(options)}")],
            **_record(node, Status.SERVE_FAILED, issue),
        }

    # ---------------------------------------------------------------- terminate (retry limit)
    def terminate(state: AgentState) -> dict:
        # Keep the failing node's status and final_message: they carry the real issue.
        return {
            "session_ended": True,
            "redirect_to_home": True,
            "options": [],
            "messages": [
                _say(
                    f"We're very sorry: we've hit the maximum number of retries, so I have to end this session. "
                    f"Taking you back to the home page. We hope to serve you better next time at {RESTAURANT_NAME}!"
                )
            ],
            "events": [{"node": "terminate", "status": state["status"], "issue": "retry limit reached"}],
        }

    # ---------------------------------------------------------------- end_session (user's choice)
    def end_session(state: AgentState) -> dict:
        return {
            "session_ended": True,
            "options": [],
            "messages": [_say(f"No problem! Thanks for visiting {RESTAURANT_NAME}! Have a lovely day.")],
            **_record("end_session", Status.SESSION_ENDED_BY_USER, "session ended at the user's request"),
        }

    # ---------------------------------------------------------------- routing
    def after_extract(state: AgentState) -> str:
        return {
            Status.ORDER_EXTRACTED: "order_confirm",
            Status.EXIT_REQUESTED: "end_session",
        }.get(state["status"], "take_order")

    def after_confirm(state: AgentState) -> str:
        return {
            Status.ORDER_AVAILABLE: "cook",
            Status.ORDER_RETRY_LIMIT_REACHED: "terminate",
        }.get(state["status"], "await_decision")

    def after_decision(state: AgentState) -> str:
        st = state["status"]
        if st == Status.PARTIAL_ACCEPTED:
            return "cook"
        if st == Status.NEW_ORDER_REQUESTED:
            return "extract_order" if state.get("carry_over_order") else "take_order"
        if st == Status.EXIT_REQUESTED:
            return "end_session"
        return "await_decision"

    def after_cook(state: AgentState) -> str:
        return {Status.COOKED: "serve", Status.COOK_RETRY_LIMIT_REACHED: "terminate"}.get(state["status"], "await_decision")

    def after_serve(state: AgentState) -> str:
        return {Status.SERVED: END, Status.SERVE_RETRY_LIMIT_REACHED: "terminate"}.get(state["status"], "await_decision")

    g = StateGraph(AgentState)
    for name, fn in [
        ("greet", greet),
        ("take_order", take_order),
        ("extract_order", extract_order),
        ("order_confirm", order_confirm),
        ("await_decision", await_decision),
        ("cook", cook),
        ("serve", serve),
        ("terminate", terminate),
        ("end_session", end_session),
    ]:
        g.add_node(name, fn)

    g.add_edge(START, "greet")
    g.add_edge("greet", "take_order")
    g.add_edge("take_order", "extract_order")
    g.add_conditional_edges("extract_order", after_extract, ["order_confirm", "end_session", "take_order"])
    g.add_conditional_edges("order_confirm", after_confirm, ["cook", "await_decision", "terminate"])
    g.add_conditional_edges("await_decision", after_decision, ["cook", "extract_order", "take_order", "end_session", "await_decision"])
    g.add_conditional_edges("cook", after_cook, ["serve", "await_decision", "terminate"])
    g.add_conditional_edges("serve", after_serve, [END, "await_decision", "terminate"])
    g.add_edge("terminate", END)
    g.add_edge("end_session", END)

    return g.compile(checkpointer=checkpointer or InMemorySaver())
