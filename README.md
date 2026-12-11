# RAAYS FOOD INC. – OCTIVIA ordering agent

A LangGraph agent that takes a single-dish restaurant order, checks it against the menu, cooks it and serves it. It is exposed as a FastAPI backend for a frontend. There is no database: the menu and its stock live in [data/menu.json](data/menu.json).

## Quick start

```bash
uv sync
cp .env.example .env          # put your free OPENROUTER_API_KEY in .env (https://openrouter.ai/keys)

uv run fastapi dev api/api.py         # API on http://127.0.0.1:8000  (interactive docs at /docs)
uv run python agents/main.py          # or chat in the terminal
uv run pytest -v                      # 70 tests, no API key needed
```

### LLM: free models on OpenRouter

By default the LLM runs on a **free OpenRouter model** through OpenRouter's OpenAI-compatible API:

- `OPENROUTER_MODEL=openrouter/free` (default) lets OpenRouter pick whichever free model is available. To pin one, use an id ending in `:free` from [openrouter.ai/models](https://openrouter.ai/models?max_price=0), for example `meta/muse-ember-1.1:free`. Models that support structured outputs work best.
- Each request asks OpenRouter to use only providers that support structured output (`provider.require_parameters`). If structured output still fails, the parser asks for plain JSON and validates it. If the LLM call fails completely (rate limit, outage), that turn falls back to the offline keyword parser, so the agent keeps working.
- Free models have rate limits (a few requests per minute, plus a daily cap). Each user message makes one LLM call, and choosing an option by id or number makes none.

To use OpenAI instead, set `LLM_PROVIDER=openai` and `OPENAI_API_KEY`. With no key at all (or `LLM_PROVIDER=rule`), the agent uses only the offline keyword parser. That's fine for frontend work, but the LLM handles free text far better.

## Graph

```mermaid
graph TD
  START([start]) --> greet --> take_order
  take_order -- "user types (interrupt)" --> extract_order
  extract_order -- ORDER_EXTRACTED --> order_confirm
  extract_order -- "OUT_OF_SCOPE / REQUEST_UNCLEAR / ORDER_INCOMPLETE" --> take_order
  extract_order -- EXIT_REQUESTED --> end_session
  order_confirm -- ORDER_AVAILABLE --> cook
  order_confirm -- "ORDER_PARTIALLY_AVAILABLE / ORDER_NOT_AVAILABLE" --> await_decision
  order_confirm -- ORDER_RETRY_LIMIT_REACHED --> terminate
  await_decision -- PARTIAL_ACCEPTED --> cook
  await_decision -- "NEW_ORDER_REQUESTED (no dish yet)" --> take_order
  await_decision -- "NEW_ORDER_REQUESTED (dish in reply)" --> extract_order
  await_decision -- EXIT_REQUESTED --> end_session
  await_decision -- DECISION_UNCLEAR --> await_decision
  cook -- COOKED --> serve
  cook -- COOK_FAILED --> await_decision
  cook -- COOK_RETRY_LIMIT_REACHED --> terminate
  serve -- SERVED --> END([end])
  serve -- SERVE_FAILED --> await_decision
  serve -- SERVE_RETRY_LIMIT_REACHED --> terminate
  terminate --> END
  end_session --> END
```

| Node | What it does |
|------|--------------|
| `greet` | OCTIVIA's welcome; resets the counters |
| `take_order` | Pauses with `interrupt()` until the user types an order |
| `extract_order` | **LLM** pulls out the dish and quantity, or flags the input as out of scope, incomplete or a request to leave |
| `order_confirm` | Reads the menu and writes `available_qty` (0 if the dish is missing or out of stock), then decides available / partially available / not available |
| `await_decision` | Pauses for the user's choice (accept the partial quantity / new order / end); the **LLM** reads free text, while option ids and numbers skip it |
| `cook` | 60/40 probability check; stock is reduced only when cooking succeeds |
| `serve` | 60/40 probability check; on success, a thank-you message and the session ends |
| `terminate` | A retry limit was reached: apologises and sets `redirect_to_home = true` |
| `end_session` | The user chose to leave |

## State ([state.py](src/restaurant_agent/state.py))

| Field | Purpose |
|-------|---------|
| `messages` | `Annotated[list[AnyMessage], add_messages]`: user and LLM/agent messages |
| `order_details` | Menu id, dish, required/original/available qty, unit and total price |
| `dish_name`, `required_qty`, `available_qty` | Spec fields; `available_qty` is written by `order_confirm` from the menu |
| `status` | Last status code (see below). The status alone tells you which node ran and what happened |
| `final_message` | **Internal only**: `node=<node> \| status=<status> \| issue=<issue or none>`. Never sent to the user; read it at `GET /sessions/{id}/debug` |
| `order_failures`, `cook_failures`, `serve_failures` | Retry counters for each stage |
| `options` | Choices offered at the current decision point |
| `events` | Every node that ran, with its status and issue (audit trail) |
| `session_ended`, `redirect_to_home` | Flags for the frontend |

### Status codes

| Node | Statuses |
|------|----------|
| greet | `AWAITING_ORDER` |
| extract_order | `ORDER_EXTRACTED`, `OUT_OF_SCOPE`, `GREETED`, `REQUEST_UNCLEAR`, `ORDER_INCOMPLETE`, `QUANTITY_REQUESTED`, `MENU_INQUIRY`, `EXIT_REQUESTED` |
| order_confirm | `ORDER_AVAILABLE`, `ORDER_PARTIALLY_AVAILABLE`, `ORDER_NOT_AVAILABLE`, `ORDER_RETRY_LIMIT_REACHED` |
| await_decision | `PARTIAL_ACCEPTED`, `NEW_ORDER_REQUESTED`, `DECISION_UNCLEAR`, `MENU_INQUIRY`, `EXIT_REQUESTED` |
| cook | `COOKED`, `COOK_FAILED`, `COOK_RETRY_LIMIT_REACHED` |
| serve | `SERVED`, `SERVE_FAILED`, `SERVE_RETRY_LIMIT_REACHED` |
| end_session | `SESSION_ENDED_BY_USER` |

### What OCTIVIA answers
- **In scope:** ordering, and questions about our dishes: what's on the menu, availability and stock, prices, veg options, ingredients, recommendations. Answers are written from the live menu (`MENU_INQUIRY`, never counted as a failure).
- **Out of scope:** everything else, including questions about the restaurant itself (who founded or owns it, history, staff, hours) and general knowledge (`OUT_OF_SCOPE`).
- **Dishes we don't serve** ("2 tacos", "ramen") are treated as orders and get "Sorry, X is not on the menu" (`ORDER_NOT_AVAILABLE`), never out of scope.
- **Diet preferences** ("veg", "non-vegetarian", "eggitarian") list the matching dishes as cards without an LLM call (`MENU_INQUIRY`). Eggitarian shows egg dishes plus vegetarian ones.
- **Typos are matched to the menu** ("chiken biriyani", "margarita", "gulab jamon", "menue"). Every typed word must closely match a word of one dish, so "chicken" alone or dishes we don't serve ("samosa", "garlic bread") never match the wrong item.
- **Greetings** ("Hey Octivia", "hi there", "good morning") get a friendly welcome back, not out of scope (`GREETED`).
- **"I'm hungry"** (or "starving", "feed me") replies "Okay mate, let me help you here with our menu!" and shows every dish as cards (`MENU_INQUIRY`).
- **Vague messages** ("something", "hmm", "food", gibberish) get "Cannot understand your request, please specify more" (`REQUEST_UNCLEAR`, not an order retry).
- **Asking about a single dish** ("do you have biryani?") gets an answer plus "Would you like to order it?" and a quantity picker. "yes" asks how many, "yes, 2" or "2" orders it, "no" moves on.
- **"Show me the menu"** returns every dish as cards. Tapping one sends `select_dish:<id>`, and the agent asks how many (`QUANTITY_REQUESTED`), capped at stock.

### Retry rules
Each stage counts its own failures. When a stage reaches its limit, the session ends with an apology and `redirect_to_home = true` (send the user back to the first page).

| Stage | Counts as a failure | Limit |
|-------|---------------------|-------|
| order_confirm | Partially available or not available | 3 |
| cook | Probability check fails | 2 |
| serve | Probability check fails | 2 |

If the 3rd order failure is a *partial* match, the user can still take the available quantity or end the session. Only "new order" is withdrawn. Out-of-scope or incomplete input never counts as a failure. All limits and success rates can be changed in `.env`.

## API

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/menu`, `/menu/{item_id}` | The menu with current stock |
| `POST` | `/sessions` | Start a session → greeting. Optional body `{"message": "2 pizzas"}` also sends the first order |
| `POST` | `/sessions/{id}/messages` | `{"message": "..."}`: free text, an option id (`accept_partial`, `new_order`, `end`), `select_dish:<id>` (dish tapped on a card) or `order_dish:<id>:<qty>` (quantity picker) |
| `GET` | `/sessions/{id}` | Session view and chat history |
| `GET` | `/sessions/{id}/debug` | **Internal**: `final_message`, counters, node event trail |
| `DELETE` | `/sessions/{id}` | Discard a session |
| `GET` | `/sessions`, `/health` | Utility |

Each turn returns:

```json
{
  "session_id": "b749…",
  "reply": "Your order is partially available: you asked for 3 x Butter Chicken, but we only have 2 right now. …",
  "replies": ["…"],
  "status": "ORDER_PARTIALLY_AVAILABLE",
  "awaiting_input": "decision",
  "options": [{"id": "accept_partial", "label": "Order the 2 available instead"},
              {"id": "new_order", "label": "Place a new order for something else"},
              {"id": "end", "label": "End the session"}],
  "order": {"dish_name": "Butter Chicken", "required_qty": 3, "available_qty": 2, "unit_price": 329, "total_price": 987, "menu_item_id": "M005"},
  "menu_items": [],
  "quantity_prompt": null,
  "session_ended": false,
  "redirect_to_home": false
}
```

For the frontend: show `reply`; when `options` is non-empty, render them as buttons that post the option `id`; when `menu_items` is non-empty, render dish cards that post `select_dish:<id>`; when `quantity_prompt` is set, show a picker from 1 to `max_qty` that posts `order_dish:<id>:<qty>`; when `awaiting_input` is `null` the session is over; when `redirect_to_home` is true, go back to the first page. Error codes: 404 unknown session, 409 message sent to an ended session, 422 empty message.

## Web UI

The Next.js frontend is in [restaurant-agent-UI/](restaurant-agent-UI/). See its README.

## Layout

```
data/menu.json                  menu + stock (edit freely)
src/restaurant_agent/
  config.py                     names, limits, probabilities, env settings
  state.py                      AgentState + Status codes
  menu.py                       JSON menu store, fuzzy dish lookup, stock
  llm.py                        LLM parser for OpenRouter/OpenAI (+ JSON and offline fallbacks)
  chance.py                     60/40 probability function + failure reasons
  graph.py                      LangGraph nodes, edges, interrupts
  service.py                    sessions ↔ graph threads
  api.py                        FastAPI app
  cli.py                        terminal chat
api/api.py, agents/main.py      entry points
tests/                          pytest suite
docs/TEST_CASES.md              test case register
```

Notes: sessions and stock are held in memory, so a restart resets both (set `PERSIST_STOCK=true` to write stock back to `menu.json`). Swap `InMemorySaver` for a persistent LangGraph checkpointer when you add a database.
