# Architecture & Safety Decisions

## 1. Safety Rules Live in the Service Layer, Not in the Prompt

**Context:** Twiggy Genie enforces diet hierarchy, strict allergen exclusions, restaurant open status, budget checks, extra confirmation above ?2,000, and single-use `confirmation_id` matching the exact cart.

**Decision:** All safety invariants live in `app/rules.py` and are enforced in `app/service.py` (with row-level locking on the user row and fail-closed checks at `add_to_cart`, `preview_order`, and `place_order`), rather than relying on system prompt instructions.

**Why:**
- **Prompts are bypassable:** An LLM can be talked around, hallucinate, or misread an ingredient alias (e.g., *peanuts* vs. *peanut*). Code cannot be persuaded.
- **Fail-closed guarantees:** If allergen metadata is missing or unknown, `rules.py` blocks the dish by default (`ALLERGEN_UNKNOWN`).
- **State consistency:** A restaurant can close after a dish is added, or a cart can change after preview. Re-checking inside the database transaction with a single-use, expiring, cart-hashed `confirmation_id` prevents race conditions and stale orders.
- **Honest limit:** The backend guarantees a fresh preview of the exact cart, not that a human actually saw it—because an external MCP client could call `preview_order` and `place_order` back to back. Genie closes that gap in its own app code with an explicit human "yes" gate.
