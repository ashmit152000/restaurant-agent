# OCTIVIA – Test Case Register

Run them all with `uv run pytest -v`. Each row maps to a test function (`test_tcNN_...`).

**How the tests stay deterministic**
- The 60/40 probability function is replaced with a scripted sequence of outcomes (`Scripted` in [tests/conftest.py](../tests/conftest.py)). With no script it always succeeds. TC25 checks the real function separately.
- The LLM is replaced with the offline `RuleBasedOrderParser`, so no API key is needed. TC29–TC31 and TC37–TC38 test the LLM parser (OpenRouter/OpenAI) against a fake client.
- Every test uses a temporary copy of `data/menu.json`, so the real stock is never changed.

Stock used in the scenarios: Margherita Pizza 10, Farmhouse Pizza 3, Butter Chicken 2, Gulab Jamun 1, Chicken Burger 0, Fish and Chips 0. Sushi is not on the menu.

Last run: **70 passed** (55 test cases; TC27 runs 8 parametrised inputs, TC38 runs 4).

## 1. LLM order extraction (`extract_order`) — [tests/test_agent_flows.py](../tests/test_agent_flows.py)

| ID | Scenario | Input | Expected | Result |
|----|----------|-------|----------|--------|
| TC01 | Out-of-scope request | "What's the weather in Delhi today?" | `OUT_OF_SCOPE`, the user is told OCTIVIA is not a general-purpose agent, and it waits for an order. Does not count as an order retry. | PASS |
| TC02 | Food intent, no dish | "I want to order" | `ORDER_INCOMPLETE`, asks which dish | PASS |
| TC03 | More than one dish | "2 pizzas and 3 dosas" | `ORDER_INCOMPLETE`, "one dish per order" | PASS |
| TC04 | Quantity missing, then a bare number | "I want masala dosa" → "2" | `ORDER_INCOMPLETE` ("How many?"), then `SERVED` with qty 2 | PASS |
| TC05 | User leaves at the order prompt | "bye" | `SESSION_ENDED_BY_USER`, no redirect | PASS |

## 2. Order confirmation (`order_confirm`) and the user's decision (`await_decision`)

| ID | Scenario | Input | Expected | Result |
|----|----------|-------|----------|--------|
| TC06 | Available → cook → serve (happy path) | "2 margherita pizzas please" | Statuses `ORDER_AVAILABLE → COOKED → SERVED`, a thank-you message, total ₹598, stock 10 → 8 | PASS |
| TC07 | Partially available, user accepts | "5 farmhouse pizza" → "yes, the 3 is fine" | `ORDER_PARTIALLY_AVAILABLE` (available 3), options accept/new/end → `PARTIAL_ACCEPTED` → `SERVED` with qty 3 | PASS |
| TC08 | Partially available, new order in the same reply | "5 butter chicken" → "no, give me 2 masala dosa instead" | Goes straight to the new order → `SERVED` 2 × Masala Dosa | PASS |
| TC09 | Partially available, user ends | "4 butter chicken" → "end" | `SESSION_ENDED_BY_USER` | PASS |
| TC10 | Not available (out of stock) | "1 chicken burger" | `ORDER_NOT_AVAILABLE`, `available_qty = 0`, apology, options new/end, issue "out of stock" | PASS |
| TC11 | Not available (not on the menu) | "I want 2 sushi" | `ORDER_NOT_AVAILABLE`, `available_qty = 0`, issue "not on the menu" | PASS |
| TC12 | Not available → new order | "1 chicken burger" → "new_order" → "3 garlic naan" | `NEW_ORDER_REQUESTED` (asks for an order) → `SERVED` | PASS |
| TC13 | Order retry limit (3) | Three dishes in a row that can't be ordered | `ORDER_RETRY_LIMIT_REACHED`, apology, `session_ended`, `redirect_to_home = true` | PASS |
| TC14 | Partial on the 3rd (last) attempt | Two unavailable dishes, then "2 gulab jamun" (1 in stock) | Only accept/end are offered (no new order) → accept → `SERVED` | PASS |
| TC15 | Reply that can't be understood | "1 chicken burger" → "hmm" → "2" | `DECISION_UNCLEAR`, options re-asked, then option 2 = end → `SESSION_ENDED_BY_USER` | PASS |

## 3. Cook (`cook`, 60/40 probability)

| ID | Scenario | Script | Expected | Result |
|----|----------|--------|----------|--------|
| TC16 | Cook fails, user orders again | cook = [fail] | `COOK_FAILED`, apology with the reason, options new/end, `final_message` names `cook` → new order `SERVED` | PASS |
| TC17 | Cook fails, user ends | cook = [fail] | `SESSION_ENDED_BY_USER` | PASS |
| TC18 | Cook retry limit (2) | cook = [fail, fail] | `COOK_RETRY_LIMIT_REACHED`, `redirect_to_home = true` | PASS |
| TC19 | Failed cook keeps the stock | cook = [fail] | Biryani stock stays at 8 | PASS |

## 4. Serve (`serve`, 60/40 probability)

| ID | Scenario | Script | Expected | Result |
|----|----------|--------|----------|--------|
| TC20 | Serve fails, user orders again | serve = [fail] | `SERVE_FAILED`, apology with the reason → "new order" → `SERVED` | PASS |
| TC21 | Serve fails, user ends | serve = [fail] | `SESSION_ENDED_BY_USER` | PASS |
| TC22 | Serve retry limit (2) | serve = [fail, fail] | `SERVE_RETRY_LIMIT_REACHED`, `redirect_to_home = true` | PASS |
| TC23 | Each stage counts its own failures | order ✗, cook ✗, serve ✗, then success | Counters (1, 1, 1), then `SERVED` | PASS |

## 5. State and the internal `final_message`

| ID | Scenario | Expected | Result |
|----|----------|----------|--------|
| TC24 | `final_message` format and privacy | `node=cook \| status=COOK_FAILED \| issue=cooking 1 x Chicken Biryani failed: …`. Never in the user's reply or response body; only at `/debug`. | PASS |

## 6. Components — [tests/test_components.py](../tests/test_components.py)

| ID | Scenario | Expected | Result |
|----|----------|----------|--------|
| TC25 | Probability function is 60/40 | 20,000 seeded runs give a success rate between 58% and 62% | PASS |
| TC26 | Probability edge cases | Rate 1.0 always succeeds, 0.0 always fails, 1.5 raises an error | PASS |
| TC27 | Menu matching (8 inputs) | Exact names, plurals, upper case, aliases ("pbm"), "&"; unknown or empty → none | PASS |
| TC28 | Writing stock back to the file | Only written to `menu.json` when `PERSIST_STOCK=true` | PASS |
| TC29 | OpenAI parser request | Sends the model, the schema, and a system prompt with the menu and OCTIVIA's role | PASS |
| TC30 | Decision shortcut | Option ids and numbers skip the LLM; free text calls it | PASS |
| TC31 | LLM outage | Falls back to the rule-based parser | PASS |
| TC37 | Free model without structured output | Retries asking for plain JSON (even with text around it) and validates it | PASS |
| TC38 | Choosing the provider (4 cases) | OpenRouter with a key → `openrouter/free` at `openrouter.ai/api/v1`; no key → rule-based; OpenAI with a key → LLM; `rule` → rule-based | PASS |

## 7. HTTP API — [tests/test_api.py](../tests/test_api.py)

| ID | Scenario | Expected | Result |
|----|----------|----------|--------|
| TC32 | `GET /menu`, `GET /menu/{id}` | 12 items, restaurant name, 404 for an unknown id | PASS |
| TC33 | Full session over HTTP | `POST /sessions` → partial → `accept_partial` → `SERVED`; history readable; no `final_message` | PASS |
| TC34 | First order sent when the session starts | `POST /sessions {"message": "1 mango lassi"}` → greeting + `SERVED` | PASS |
| TC35 | Error codes | 404 unknown session, 422 empty message, 409 after the session ended, 204 delete | PASS |
| TC36 | Retry limit over HTTP + debug endpoint | `redirect_to_home = true`; `/debug` shows `node=cook` and a final `terminate` event | PASS |

## 8. Menu questions, menu cards and quantity picker — [tests/test_agent_flows.py](../tests/test_agent_flows.py), [tests/test_api.py](../tests/test_api.py)

| ID | Scenario | Input | Expected | Result |
|----|----------|-------|----------|--------|
| TC39 | Menu question is answered | "Do you have Pizzas ?" | `MENU_INQUIRY`, both pizzas with prices; not out of scope; not counted as a failure | PASS |
| TC40 | Question about a sold-out dish | "is there any burger?" | Answer says it's sold out | PASS |
| TC41 | Question about an unknown dish | "do you have sushi?" | "couldn't find that" + whole menu as cards | PASS |
| TC42 | Menu question at a decision prompt | not available → "what else do you have?" | `MENU_INQUIRY`, options kept, cards shown; then an order in the reply → `SERVED` | PASS |
| TC43 | Order phrased as a question | "Can I get 2 margherita pizzas?" | Treated as an order → `SERVED` | PASS |
| TC44 | The LLM's answer text is used | Stubbed LLM answer | Reply is the LLM's answer | PASS |
| TC45 | "Show me your menu" | — | 12 cards with live stock | PASS |
| TC46 | Question about a category | "Do you have pizzas?" | Cards for only the 2 pizzas | PASS |
| TC47 | Tap a dish, then choose a quantity | `select_dish:M002` → "2" | `QUANTITY_REQUESTED` with `max_qty` 3 (= stock) → `SERVED` 2 | PASS |
| TC48 | Tap a dish at a decision prompt | not available → `select_dish:M006` → "3" | Asks how many (max 12) → `SERVED` | PASS |
| TC49 | Tap a sold-out dish | `select_dish:M012` | `ORDER_NOT_AVAILABLE` | PASS |
| TC50 | Quantity typed in words after picking | "3 please" | Uses the picked dish → `SERVED` 3 | PASS |
| TC51 | Cards and picker over HTTP | menu → `select_dish:M005` → "2" | `menu_items` (12), `quantity_prompt.max_qty` 2, `SERVED` | PASS |
| TC52 | Question about one dish offers to order it | "Do you have chicken biryani?" | "Would you like to order Chicken Biryani?" + picker (max 8) | PASS |
| TC53 | "yes" after the offer | "is masala dosa available?" → "yes" → "2" | `QUANTITY_REQUESTED` → `SERVED` | PASS |
| TC54 | "yes" with a quantity | "do you have mango lassi?" → "yes, 3 please" | `SERVED` 3 × Mango Lassi | PASS |
| TC55 | "no" after the offer | "no thanks" | "No worries…", no picker, no failure counted | PASS |
| TC56 | A sold-out dish isn't offered | "is the chicken burger available?" | Says sold out; no picker | PASS |
| TC57 | Quantity-picker message | `order_dish:M002:3` | `SERVED` 3 × Farmhouse Pizza, no LLM call | PASS |
| TC58 | Picker message at a decision prompt | not available → `order_dish:M006:2` | `SERVED` | PASS |
| TC59 | Ask about one dish at a decision prompt, then "yes" | not available → "do you have butter chicken?" → "yes" → "2" | Picker (max 2) → `QUANTITY_REQUESTED` → `SERVED` | PASS |
| TC60 | Questions about the restaurant itself are out of scope | "Who made this restaurant?" | `OUT_OF_SCOPE` | PASS |

## Not covered by the automated tests
- The real free model's understanding of phrasing (it is mocked). Try it by hand with `OPENROUTER_API_KEY` set: `uv run python agents/main.py`.
- Two requests for the same last items of stock at the same time. Stock is only reduced when cooking succeeds, so two sessions can both be told a dish is available.
