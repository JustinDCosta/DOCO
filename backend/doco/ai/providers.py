"""Talk to whichever model the family has configured."""
import httpx

from .. import security

KINDS = {
    "openai": "OpenAI compatible (OmniBridge, OpenAI, Ollama, OpenRouter)",
    "anthropic": "Anthropic",
    "gemini": "Google Gemini API",
}
TIMEOUT = 240

# Replaced by tests.
transport: httpx.BaseTransport | None = None


class AIError(Exception):
    pass


def complete(provider, system: str, prompt: str) -> str:
    base = provider["base_url"].rstrip("/")
    key = security.unseal(provider["api_key"])
    kind = provider["kind"]
    if kind == "openai":
        url = f"{base}/chat/completions"
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        body = {"model": provider["model"], "messages": [
            {"role": "system", "content": system}, {"role": "user", "content": prompt}]}
        if provider["effort"]:
            body["reasoning_effort"] = provider["effort"]
    elif kind == "anthropic":
        url = f"{base}/v1/messages"
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {"model": provider["model"], "max_tokens": 4000, "system": system,
                "messages": [{"role": "user", "content": prompt}]}
    else:
        url = f"{base}/models/{provider['model']}:generateContent"
        headers = {"x-goog-api-key": key}
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}]}

    try:
        with httpx.Client(timeout=TIMEOUT, transport=transport) as http:
            res = http.post(url, json=body, headers=headers)
    except httpx.HTTPError as exc:
        raise AIError(f"Couldn't reach {provider['name']}.") from exc
    if res.status_code >= 400:
        raise AIError(f"{provider['name']} answered {res.status_code}: {res.text[:200]}")
    try:
        data = res.json()
        if kind == "openai":
            return data["choices"][0]["message"]["content"] or ""
        if kind == "anthropic":
            return "".join(b.get("text", "") for b in data["content"])
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise AIError(f"{provider['name']} sent a reply DOCO couldn't read.") from exc
