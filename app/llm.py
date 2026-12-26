import os
import httpx

GROQ = "https://api.groq.com/openai/v1/chat/completions"
GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"


OLLAMA = "http://localhost:11434/v1/chat/completions"
USAGE = []  # (model, tokens), read by the eval script


def providers():
    if os.getenv("OLLAMA_MODEL"):  # local development and evals only
        return [(OLLAMA, None, os.environ["OLLAMA_MODEL"])]
    return [(GROQ, "GROQ_API_KEY", "openai/gpt-oss-120b"), (GROQ, "GROQ_API_KEY", "openai/gpt-oss-20b"),
            (GEMINI, "GEMINI_API_KEY", os.getenv("GEMINI_MODEL", "gemini-3.8-flash"))]


def adapt(message, url):
    """Gemini wants a thought signature on tool calls; Groq rejects the extra field."""
    if "tool_calls" not in message:
        return message
    calls = []
    for c in message["tool_calls"]:
        c = dict(c)
        if url == GEMINI:
            c.setdefault("extra_content", {"google": {"thought_signature": "skip_thought_signature_validator"}})
        else:
            c.pop("extra_content", None)
        calls.append(c)
    return {**message, "tool_calls": calls}


async def complete(messages, tools):
    errors = []
    async with httpx.AsyncClient(timeout=180 if os.getenv("OLLAMA_MODEL") else 30) as http:
        for url, key, model in providers():
            if key and not os.getenv(key):
                continue
            try:
                r = await http.post(url, headers={"Authorization": f"Bearer {os.environ[key]}"} if key else {}, json={
                    "model": model, "messages": [adapt(m, url) for m in messages], "tools": tools})
                r.raise_for_status()
                data = r.json()
                m = data["choices"][0]["message"]
                USAGE.append((model, data.get("usage", {}).get("total_tokens", 0)))
                return {k: m[k] for k in ("role", "content", "tool_calls") if m.get(k) is not None}
            except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
                errors.append(f"{model}: {type(e).__name__} {getattr(getattr(e, 'response', None), 'status_code', '')}")
    raise RuntimeError("All models failed: " + "; ".join(errors or ["no API key set"]))
