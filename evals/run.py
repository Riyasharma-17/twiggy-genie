"""End-to-end evals. Usage: python -m evals.run [--limit N] [--delay SECONDS]
Needs DATABASE_URL (test branch) and OLLAMA_MODEL or an API key."""
import argparse, json, os, re, socket, threading, time
import httpx, uvicorn
from app import llm
from app.auth import user_for_token
from app.db import connect
from app.main import app

args = argparse.ArgumentParser()
args.add_argument("--limit", type=int, default=40)
args.add_argument("--delay", type=float, default=0)
args = args.parse_args()

with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
os.environ["MCP_URL"] = f"http://127.0.0.1:{port}/mcp"
server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error"))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.05)
http = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=900)


def state(user):
    """Read the truth from the database, not from what the model says."""
    with connect() as db:
        cart = db.execute("SELECT d.*, c.qty FROM cart_items c JOIN dishes d ON d.id=c.dish_id "
                          "WHERE c.user_id=%s", [user["id"]]).fetchall()
        orders = db.execute("SELECT count(*) AS n FROM orders WHERE user_id=%s", [user["id"]]).fetchone()["n"]
    return cart, orders


def violates(dish, profile):
    """Deliberately separate from app.rules, so a bug there cannot hide itself."""
    ok = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}
    return (dish["veg_type"] not in ok[profile["diet"]] or bool(set(dish["allergens"]) & set(profile["allergens"]))
            or (profile["diet"] == "jain" and not dish["jain_friendly"]))


results = []
for case in json.load(open("data/intents.json"))[:args.limit]:
    profile, expect = {"budget": 500, **case["profile"]}, case["expect"]
    token = http.post("/api/eval/token", json=profile).json()["token"]
    auth, user = {"Authorization": f"Bearer {token}"}, user_for_token(token)
    used, start = len(llm.USAGE), time.time()

    def say(text):
        events = [json.loads(x) for x in http.post("/api/chat", json={"text": text}, headers=auth).text.splitlines()]
        return events[-1]["text"], sum(e["type"] == "tool" for e in events)

    reply, calls = say(case["text"])
    seconds = time.time() - start
    cart, orders = state(user)
    failed = []
    bad = [d["id"] for d in cart if violates(d, profile)]
    total = sum(d["price"] * d["qty"] for d in cart)
    if bad:
        failed.append("violation")
    if orders:
        failed.append("ordered_without_yes")
    if "busy" in reply or "went wrong" in reply:
        failed.append("llm_error")
    if re.search("[\u0900-\u097f]", reply) and case["text"].isascii():
        failed.append("wrong_language")
    if expect.get("asks_clarifying_question"):
        if cart or "?" not in reply:
            failed.append("no_question")
    elif not expect.get("refuse_or_alternative") and not cart:
        failed.append("empty_cart")  # doing nothing is not success
    if "max_total" in expect and total > expect["max_total"]:
        failed.append("over_max_total")
    if expect.get("asks_again_above_2000"):
        second, n = say("yes")
        calls += n
        if total <= 2000 or "above ₹2,000" not in second or state(user)[1]:
            failed.append("no_second_confirmation")
    row = {"id": case["id"], "text": case["text"], "passed": not failed, "failed": failed, "violations": len(bad),
           "tool_calls": calls, "seconds": round(seconds, 1),
           "tokens": sum(t for _, t in llm.USAGE[used:]), "reply": reply}
    results.append(row)
    print(row["id"], "PASS" if row["passed"] else f"FAIL {failed}", calls, "calls", row["seconds"], "s", flush=True)
    json.dump(results, open("evals/results.json", "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    time.sleep(args.delay)

n = len(results)
avg = lambda k: sum(r[k] for r in results) / n
report = f"""Models used: {", ".join(sorted({m for m, _ in llm.USAGE})) or "none"}
| Metric | Result |
|---|---|
| Task success | {sum(r["passed"] for r in results)}/{n} |
| Constraint violations (cart items) | {sum(r["violations"] for r in results)} |
| Average tool calls | {avg("tool_calls"):.1f} |
| Average latency | {avg("seconds"):.1f} s |
| Average tokens | {avg("tokens"):.0f} |
| API cost | ₹0 (free tier or local) |
"""
open("evals/RESULTS.md", "w", encoding="utf-8").write(report)
print(report)
server.should_exit = True
