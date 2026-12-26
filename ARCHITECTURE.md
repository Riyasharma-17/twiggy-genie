# Architecture

One FastAPI service on Render, Postgres on Neon.

    Browser -> /api/chat -> Genie loop -> MCP client -> /mcp -> service.py -> rules.py -> Postgres
    Cursor / Inspector ------------------------------> /mcp

- **Rules live in code** (`rules.py`, called by `service.py`), so REST, MCP and Genie behave the same.
- **Confirmation id:** bound to user and cart hash, expires in 5 minutes, single use, row lock.
- **Yes gate:** Genie's model never gets `place_order`. Code calls it after an explicit yes to a preview code displayed.
- **Injection:** restaurant descriptions are never returned by any tool.
- **LLM:** Groq 120b, then Groq 20b, then Gemini. Ollama for local development.

## Limits
- MCP clients can call preview and place back to back; the server cannot prove a human said yes.
- One token per user: logging in again replaces it.
- Opening hours are not enforced, only `is_open`.
- Replies are not token-streamed; the tool trace is.
