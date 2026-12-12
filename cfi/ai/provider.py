"""Provider-independent AI completion for Gemini, Claude (Anthropic) and OpenAI.

Rules enforced here, not left to callers:
- A call only happens for a provider the tenant has explicitly consented to (see cfi/services/ai_consent.py).
- Keys come from settings, never from the request, and are never logged or returned.
- Customer text is data. Callers must wrap it as untrusted content; this layer does not interpret it.
"""
import httpx

from cfi.core.config import Settings

PROVIDERS = ("gemini", "anthropic", "openai")
TIMEOUT_SECONDS = 45.0


class AIProviderError(Exception):
    """Raised when a provider is missing configuration or its request fails. Carries no key material."""


def is_configured(provider: str, settings: Settings) -> bool:
    return bool({
        "gemini": settings.gemini_api_key,
        "anthropic": settings.anthropic_api_key,
        "openai": settings.openai_api_key,
    }.get(provider))


def _model(provider: str, settings: Settings) -> str:
    return {
        "gemini": settings.gemini_model,
        "anthropic": settings.anthropic_model,
        "openai": settings.openai_model,
    }[provider]


def complete(provider: str, system: str, user: str, settings: Settings) -> str:
    """Return the model's text answer. Raises AIProviderError on any failure."""
    if provider not in PROVIDERS:
        raise AIProviderError("unsupported_provider")
    if not is_configured(provider, settings):
        raise AIProviderError("provider_not_configured")
    model = _model(provider, settings)
    try:
        if provider == "gemini":
            response = httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": settings.gemini_api_key, "Content-Type": "application/json"},
                json={"systemInstruction": {"parts": [{"text": system}]},
                      "contents": [{"parts": [{"text": user}]}],
                      "generationConfig": {"temperature": 0.1}},
                timeout=TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            return response.json()["candidates"][0]["content"]["parts"][0]["text"]

        if provider == "anthropic":
            response = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": settings.anthropic_api_key,
                         "anthropic-version": "2023-06-01",
                         "content-type": "application/json"},
                json={"model": model, "max_tokens": 1024, "temperature": 0.1,
                      "system": system,
                      "messages": [{"role": "user", "content": user}]},
                timeout=TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            blocks = response.json()["content"]
            return "".join(b["text"] for b in blocks if b.get("type") == "text")

        response = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={"model": model, "temperature": 0.1,
                  "messages": [{"role": "system", "content": system},
                               {"role": "user", "content": user}]},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise AIProviderError("provider_request_failed") from exc
