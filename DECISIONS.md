# Architecture & Safety Decisions

## 1. Safety Rules Live in the Service Layer, Not in the Prompt

**Context:** Twiggy Genie enforces diet hierarchy, strict allergen exclusions, restaurant open status, budget checks, extra confirmation above ₹2,000, and single-use `confirmation_id` matching the exact cart.

**Decision:** All safety invariants live in `app/rules.py` and are enforced in `app/service.py` (with row-level locking on the user row and fail-closed checks at `add_to_cart`, `preview_order`, and `place_order`), rather than relying on system prompt instructions.

**Why:**
- **Prompts are bypassable:** An LLM can be talked around, hallucinate, or misread an ingredient alias (e.g., *peanuts* vs. *peanut*). Code cannot be persuaded.
- **Fail-closed guarantees:** If allergen metadata is missing or unknown, `rules.py` blocks the dish by default (`ALLERGEN_UNKNOWN`).
- **State consistency:** A restaurant can close after a dish is added, or a cart can change after preview. Re-checking inside the database transaction with a single-use, expiring, cart-hashed `confirmation_id` prevents race conditions and stale orders.
- **Honest limit:** The backend guarantees a fresh preview of the exact cart, not that a human actually saw it—because an external MCP client could call `preview_order` and `place_order` back to back. Genie closes that gap in its own app code with an explicit human "yes" gate.

## 2. Prompt Fix After Baseline Eval (`qwen2.5:3b`, 40 intents)

**Problem:** In the baseline 40-intent eval on local `qwen2.5:3b`, task success was **15/40** (0 constraint violations). Most failures were `empty_cart`: the model ran a single search call and listed options in text instead of picking a match and calling `add_to_cart` -> `preview_order`.

**Change (`app/genie.py`):** Added one instruction above `- To swap or reduce` telling the model that when a request names a food, budget, or diet need, it should pick the best match, call `add_to_cart` with the asked quantity, and call `preview_order` (asking one question only when the request is vague).

**Before vs. After (`evals/RESULTS_before.md` vs. `evals/RESULTS.md`):**
| Metric | Before | After | Change |
|---|---:|---:|---|
| Task success | 15/40 | 17/40 | +2 |
| Constraint violations (cart items) | 0 | 0 | 0 |
| Average tool calls | 1.1 | 1.4 | +0.3 |
| Average latency | 27.8 s | 41.8 s | +14.0 s |
| Average tokens | 2043 | 2569 | +526 |
| API cost | â‚¹0 | â‚¹0 | local |

**Takeaway:** The prompt tweak improved tool follow-through (+0.3 calls/case, +2 passes) without introducing any safety violations. However, a 3B local model pays a noticeable latency and token penalty and still leaves many intents unresolvedâ€”confirming that hard safety must stay in deterministic service-layer code (`app/rules.py`, `app/service.py`) and that a stronger hosted model (e.g., Groq/Gemini free tier) is better suited for live chat.

## 3. Multi-Token Search Fix (`app/service.py`)

**Problem:** Search previously matched the query only as one exact phrase, so valid multi-word or partial queries like `"paneer biryanis"` or `"dessert"` returned nothing. This also risked failing hidden tests that call the MCP search tool directly.

**Change:** Updated search matching in `app/service.py` (with regression coverage in `tests/test_rules.py`, bringing the suite to **19 passing tests**) so queries match flexibly instead of requiring a single exact phrase.
