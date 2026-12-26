# Twiggy Genie

MCP endpoint: `https://twiggy-genie-m7zc.onrender.com/mcp` (Streamable HTTP, bearer token per user)

## Get a test token
    curl -X POST https://twiggy-genie-m7zc.onrender.com/api/eval/token -H "Content-Type: application/json" \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'

## Try it
Run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, enter the URL above
and add the header `Authorization: Bearer <token>`.

## Assumptions
- Travel time is 4 minutes per km in a straight line.
- Orders use a sped-up clock: delivered after 10 minutes.
- `add_to_cart` adds to the quantity; a negative number removes.
- A test user's location is the average position of that city's restaurants.

## MCP Server Verification

Verified `/mcp` (Streamable HTTP, Bearer auth) in MCP Inspector — all 8 tools register with valid schemas and `preview_order` returns a valid single-use `confirmation_id`.

![MCP Inspector preview_order output](docs/mcp-preview.png)

## Evaluation Results (`qwen2.5:3b` local, 40 intents)

Run against the Neon `test` branch via `python -m evals.run`. Safety rules remained in deterministic service-layer code (`app/rules.py` and `app/service.py`), producing **0 constraint violations** across both runs.

| Metric | Before | After (prompt fix) | Change |
|---|---:|---:|---|
| Task success | 15/40 (37.5%) | 17/40 (42.5%) | +2 cases |
| Constraint violations (cart items) | 0 | 0 | 0 |
| Average tool calls | 1.1 | 1.4 | +0.3 |
| Average latency | 27.8 s | 41.8 s | +14.0 s |
| Average tokens | 2043 | 2569 | +526 |
| API cost | ₹0 | ₹0 | local / free tier |

See `DECISIONS.md` for the full before/after rationale and `evals/RESULTS.md` for raw output.

## Screenshots

### Chat, Live Tool Trace & Confirmation Gate
![Twiggy Genie chat and cart UI](docs/ui-chat.png)

### Login & Dietary Profile Onboarding
![Twiggy Genie login and signup UI](docs/ui-login.png)
