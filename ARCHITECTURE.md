# Architecture

Twiggy Genie is a food-ordering assistant built as a single FastAPI service that exposes both a web chat UI and a Streamable HTTP MCP server (`/mcp`).

The core design principle is simple: **the LLM proposes actions, and deterministic Python code decides what is actually allowed.**

## Request Flow

```text
Web UI (static/index.html) or MCP Client
        |
        | Bearer token authentication
        v
FastAPI Server (Render free tier)
  |
  +-- /api/signup
  +-- /api/login
  +-- /api/cart
  +-- /api/chat (NDJSON streaming)
  |
  +-- /mcp (Streamable HTTP, official MCP Python SDK)
        |
        | 8 schema-validated tools
        v
Agent Loop (app/genie.py)
  |
  +-- Groq / Gemini (free tier)
  |
  +-- Local Ollama (qwen2.5:3b for evaluations)
        |
        v
Deterministic Service & Rule Layer
(app/service.py, app/rules.py)
  |
  +-- Enforces dietary & allergen exclusions (fail-closed)
  +-- Checks budget limits & extra-confirmation flags
  +-- Issues single-use confirmation_id (300s TTL)
      through preview_order
        |
        v
PostgreSQL (Neon Singapore)
  |
  +-- main branch (live application)
  +-- test branch (isolated evaluations)
  |
  +-- 120 restaurants
  +-- 3,000 dishes
  +-- Users, carts, orders & confirmations
```

## Components

- **`static/index.html`:** Zero-build, single-file frontend. Handles login/signup with dietary preferences, streams NDJSON chat responses, renders live tool-call traces (`add_to_cart`, `preview_order`), and keeps the cart sidebar in sync.

- **`app/genie.py`:** Runs the tool-calling loop and streams events back to the client. Tool prompts guide behavior (e.g., selecting a match and calling `add_to_cart` → `preview_order` instead of simply listing options), but prompts are **not** treated as security boundaries.

- **`/mcp` (MCP Server):** Uses the official MCP Python SDK over Streamable HTTP with Bearer-token authentication. Exposes 8 schema-validated tools, verified using MCP Inspector (see `docs/mcp-preview.png`).

- **`app/rules.py` & `app/service.py`:** Contain all deterministic safety checks. Disallowed allergens, dietary mismatches, and unconfirmed order placements are rejected in Python, regardless of what the LLM requests.

- **`evals/run.py`:** Automated 40-intent evaluation runner executed against the isolated Neon `test` branch. Ensures evaluation runs never touch live data. Tracks task success, constraint violations, tool calls, latency, and token usage.

## Key Safety Guarantees

1. **No prompt-only safety:** Dietary and allergen rules are checked deterministically inside the service layer before items enter a cart.

2. **Two-step order confirmation:** Placing an order requires a valid, single-use `confirmation_id` returned by `preview_order`. The ID expires after 300 seconds. Nothing is ordered until the user explicitly replies `"yes"`.

3. **Fail-closed authentication & isolation:** Both `/api/*` and `/mcp` enforce Bearer-token authentication. Evaluations run against a separate Neon database branch.

4. **Zero-cost infrastructure (`₹0`):** Hosted on Render free tier + Neon free tier, with local Ollama (`qwen2.5:3b`) for repeatable offline evaluations.

## Known Trade-offs

- **Render free-tier spin-down:** The first request after inactivity takes longer because the service needs to wake up.

- **Small local model limitations:** On `qwen2.5:3b`, the prompt fix improved task success from **15/40 → 17/40**, with **0 constraint violations**. However, average latency increased (`27.8 s → 41.8 s`) and token usage increased (`2,043 → 2,569`). Stronger hosted models (Groq/Gemini free tier) handle live chat much more smoothly.

- **Test coverage:** 18 `pytest` tests cover core rules, authentication, and confirmation gates. Full multi-turn ambiguity handling remains an area for further evaluation.

