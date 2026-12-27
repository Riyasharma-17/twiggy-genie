# Twiggy Genie

**A fail-closed AI food-ordering agent and MCP server where the LLM proposes actions—and deterministic Python code decides what is actually allowed.**

Built with FastAPI, the official MCP Python SDK (Streamable HTTP), and PostgreSQL on a **₹0/month infrastructure stack**. Hard safety constraints—including dietary rules, allergen exclusions, budget checks, and two-step order confirmation—are enforced in the service layer, never left to prompt instructions.

- **Live Web App:** https://twiggy-genie-m7zc.onrender.com *(Render free tier; first load may take 30–45 seconds to wake)*
- **Live MCP Endpoint:** `https://twiggy-genie-m7zc.onrender.com/mcp` *(Streamable HTTP with per-user Bearer token authentication)*
- **Documentation:** [ARCHITECTURE.md](ARCHITECTURE.md) · [DECISIONS.md](DECISIONS.md) · [evals/RESULTS.md](evals/RESULTS.md)

---

## Why This Project Stands Out

Most LLM agent demos rely on instructions like "please don't order peanuts" in the system prompt. Twiggy Genie treats the model as **untrusted when handling safety constraints and state mutations**.

1. **Deterministic Service-Layer Guardrails (`app/rules.py`, `app/service.py`)**  
   Allergen exclusions and dietary rules (`veg`, `nonveg`, `jain`, `eggetarian`) are checked in plain Python before any dish enters the cart. This produced **zero constraint violations across all 80 evaluation runs**.

2. **Two-Step Order Confirmation Gate**  
   No order is placed until the user explicitly replies `"yes"` after reviewing an order preview. The `preview_order` tool issues a single-use `confirmation_id` that expires after 300 seconds.

3. **Standards-Compliant MCP Server (`/mcp`)**  
   Exposes **8 schema-validated tools** over Streamable HTTP with Bearer-token authentication, verified end-to-end using MCP Inspector.

4. **Isolated, Repeatable Evaluations**  
   A 40-intent benchmark runs against a dedicated Neon PostgreSQL `test` branch, ensuring evaluation runs never touch live data.

---

## Demo & Verification

### Chat, Live Tool Trace & Confirmation Gate

Shows real-time tool execution (`add_to_cart` → `preview_order`), the synced cart sidebar, and the explicit confirmation gate before placing an order.

![Twiggy Genie chat and cart UI](docs/ui-chat.png)

### Login & Dietary Profile Onboarding

Users configure their city, dietary preference, comma-separated allergens, and order budget upfront. These constraints are applied to every subsequent API and MCP request.

![Twiggy Genie login and signup UI](docs/ui-login.png)

### MCP Inspector Verification (`/mcp`)

All 8 tools register with valid schemas over Streamable HTTP with Bearer authentication. The screenshot shows `preview_order` returning a structured `confirmation_id` that passes output schema validation.

![MCP Inspector preview_order output](docs/mcp-preview.png)

---

## Evaluation Results

Run via `python -m evals.run` against the isolated Neon `test` branch. Safety rules remained in deterministic service-layer code (`app/rules.py` and `app/service.py`), producing **0 constraint violations** across every run.

| Metric | `qwen2.5:3b` (local, 40 intents) — Baseline | `qwen2.5:3b` (local, 40 intents) — Prompt fix | `openai/gpt-oss-120b` (Groq free tier, 25 intents) — Prompt + search fixes |
|---|---:|---:|---:|
| Task success | 15/40 (37.5%) | 17/40 (42.5%) | **18/25 (72.0%)** |
| Constraint violations (cart items) | 0 | 0 | **0** |
| Average tool calls | 1.1 | 1.4 | **1.9** |
| Average latency | 27.8 s | 41.8 s | **13.7 s** |
| Average tokens | 2043 | 2569 | 2953 |
| API cost | ₹0 | ₹0 | **₹0** |

*Note: `qwen2.5:3b` runs used the full 40-intent suite before the multi-token search fix; `openai/gpt-oss-120b` (single responding model on Groq) ran `--limit 25 --delay 30` with both the prompt fix and the search fix active.*

**Takeaway:** The prompt tweak improved tool follow-through on local `qwen2.5:3b` (+2 passes, +0.3 calls) at a latency/token cost. Moving to the stronger hosted model (`openai/gpt-oss-120b`) plus the search fix lifted success to **72.0%** and cut latency by two-thirds—while deterministic Python guardrails kept violations at **0** across all models. Full rationale in [`DECISIONS.md`](DECISIONS.md) and raw logs in [`evals/RESULTS.md`](evals/RESULTS.md).


This reinforces the design choice: keep hard safety rules in deterministic Python code and use a stronger hosted model (Groq/Gemini free tier) for live chat.

For the full rationale, see [DECISIONS.md](DECISIONS.md). Raw evaluation outputs are available in [evals/RESULTS.md](evals/RESULTS.md).

---

## Try the MCP Server in 30 Seconds

### 1. Generate a Scoped Test Token

```bash
curl -X POST https://twiggy-genie-m7zc.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'
```

### 2. Launch MCP Inspector

```bash
npx @modelcontextprotocol/inspector
```

Connect using these settings:

| Setting | Value |
|---|---|
| Transport | Streamable HTTP |
| URL | `https://twiggy-genie-m7zc.onrender.com/mcp` |
| Header | `Authorization: Bearer <token>` |

---

## Architecture & Tech Stack

```text
Web UI (static/index.html) or MCP Client
        │
        │ Bearer token authentication
        ▼
FastAPI Server (Render free tier)
  ├── /api/signup
  ├── /api/login
  ├── /api/cart
  ├── /api/chat (NDJSON streaming)
  └── /mcp (Streamable HTTP — 8 MCP tools)
        │
        ▼
Agent Loop (app/genie.py)
        │
        ├── Groq / Gemini free tier
        └── Local Ollama (qwen2.5:3b)
        │
        ▼
Deterministic Rules & Service Layer
(app/rules.py, app/service.py)
        │
        ▼
PostgreSQL (Neon Singapore)
  ├── main → Live data
  └── test → Evaluation data

  120 restaurants · 3,000 dishes
  Users · Carts · Orders · Confirmations
```

### Technology Stack

| Component | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, official MCP Python SDK |
| Database | PostgreSQL on Neon (Singapore) |
| Database Isolation | Separate `main` and `test` branches |
| Frontend | Single-file HTML/CSS/JS (`static/index.html`) |
| LLM Providers | Groq / Gemini free tiers; local Ollama (`qwen2.5:3b`) |
| Testing | `pytest` — 19 passing tests |
| Evaluation | 40-intent automated benchmark (`evals/run.py`) |
| Hosting | Render free tier |
| Infrastructure Cost | **₹0/month** |

---

## Assumptions & Business Rules

- **Travel time:** Estimated at 4 minutes per kilometre using straight-line distance.
- **Order delivery:** Uses a sped-up clock; orders are delivered after 10 minutes.
- **Cart quantity:** `add_to_cart` increases item quantity. A negative quantity removes items.
- **Test user location:** Defaults to the average coordinates of that city's restaurants.