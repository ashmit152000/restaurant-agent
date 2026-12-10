# restaurant-agent-UI

The Next.js frontend for **RAAYS FOOD INC.**, where customers order from OCTIVIA, the restaurant's LangGraph agent.

## Run

```bash
# 1. backend (repo root)
uv run fastapi dev api/api.py          # http://127.0.0.1:8000

# 2. frontend (this folder)
npm install
cp .env.local.example .env.local       # only if the API isn't on 127.0.0.1:8000
npm run dev                            # http://localhost:3000
```

## What's in it

- **Hero:** a pot pours coffee into a cup inside a gold-rimmed medallion with rotating lettering. An order ticket underneath cycles through the preparation steps, kept in sync with the 8-second animation.
- **The experience:** the four agent stages (order, confirm, cook, serve) with animated line icons.
- **Menu:** a printed-menu layout loaded live from `GET /menu`, with dotted price leaders, veg/non-veg marks, live stock and "order" buttons.
- **Chat drawer:**
  - an order tracker that steps through the stages as statuses arrive
  - replies revealed one by one
  - option buttons
  - in-chat menu cards (`select_dish:<id>`)
  - a quantity picker capped at stock (`order_dish:<id>:<qty>`)
  - a served card with confetti
  - an apology overlay that returns to the home page when a retry limit is hit (`redirect_to_home`)

Code map: `src/lib/api.ts` (typed API client), `src/lib/status.ts` (status → tracker stage), `src/hooks/useOctivia.ts` (chat state), `src/components/*` (UI).
