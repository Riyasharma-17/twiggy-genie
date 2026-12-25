"""The yes gate, with a scripted model and a real server."""
import json, os, socket, threading, time
import pytest

if not os.getenv("DATABASE_URL"):
    pytest.skip("needs DATABASE_URL (use a test database)", allow_module_level=True)

import httpx, uvicorn
from app import llm
from app.main import app
from app.seed import seed


def tool(name, args):
    return {"role": "assistant", "tool_calls": [{"id": name, "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}]}


async def scripted(messages, tools):
    assert "place_order" not in [t["function"]["name"] for t in tools]
    last = messages[-1]
    if last["role"] == "user" and last["content"] == "order":
        return tool("search_restaurants", {"max_price": 300})
    if last["role"] == "tool" and last["tool_call_id"] == "search_restaurants":
        dish = json.loads(last["content"][:3000].split('"dish_id": "')[1].split('"')[0].join('""'))
        return tool("add_to_cart", {"dish_id": dish})
    if last["role"] == "tool" and last["tool_call_id"] == "add_to_cart":
        return tool("preview_order", {})
    return {"role": "assistant", "content": "ok"}


def test_order_only_after_yes(monkeypatch):
    seed()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setenv("MCP_URL", f"http://127.0.0.1:{port}/mcp")
    monkeypatch.setattr(llm, "complete", scripted)
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error"))
    thread = threading.Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            time.sleep(0.05)
        http = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30)
        token = http.post("/api/eval/token", json={"diet": "veg", "city": "Pune", "budget": 500}).json()["token"]
        auth = {"Authorization": f"Bearer {token}"}
        say = lambda t: http.post("/api/chat", json={"text": t}, headers=auth).text
        assert "Order placed" not in say("yes")          # nothing previewed yet
        assert "to place the order" in say("order")
        assert "Order placed" not in say("make it two")  # voids the preview
        assert "Order placed" not in say("yes")
        say("order")
        assert "Order placed" in say("yes")
    finally:
        server.should_exit = True
        thread.join()
