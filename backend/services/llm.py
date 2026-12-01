"""Thin, provider-agnostic text generation client.

Switch provider with LLM_PROVIDER in .env (gemini | groq | ollama | anthropic).
All providers are called over plain HTTPS with httpx, except Anthropic which uses its SDK.
"""
from typing import Protocol

import httpx

from .. import config


class LLMError(Exception):
    """The model call failed (bad key, network, blocked content, ...)."""


class LLMNotConfigured(LLMError):
    """No usable provider/key is configured."""


class LLMRateLimited(LLMError):
    """The provider's rate limit or quota was hit."""


class LLMUnavailable(LLMError):
    """The provider is temporarily overloaded (HTTP 503); another model may still work."""


class LLMClient(Protocol):
    def generate(self, system: str, prompt: str, max_tokens: int = 1024, temperature: float = 0.2) -> str: ...


def _http_error(provider: str, resp: httpx.Response) -> LLMError:
    try:
        detail = resp.json()
        detail = detail.get("error", detail)
        detail = detail.get("message", detail) if isinstance(detail, dict) else detail
    except Exception:
        detail = resp.text[:200]
    code = resp.status_code
    if code == 429:
        return LLMRateLimited(f"{provider} rate limit or quota reached. Wait a minute and try again.")
    if code in (401, 403) or (code == 400 and "api key" in str(detail).lower()):
        return LLMError(f"{provider} rejected the API key ({code}). Check the key in .env.")
    if code == 503:
        return LLMUnavailable(f"{provider} is overloaded right now. Try again in a moment.")
    if code == 404:
        return LLMError(f"{provider} model not found ({detail}). Check the model name in .env.")
    return LLMError(f"{provider} error {code}: {str(detail)[:200]}")


class _HttpClient:
    provider = ""

    def __init__(self, transport: httpx.BaseTransport | None = None):
        self._transport = transport

    def _post(self, url: str, *, headers: dict, json: dict) -> dict:
        try:
            with httpx.Client(timeout=config.LLM_TIMEOUT_SECONDS, transport=self._transport) as client:
                resp = client.post(url, headers=headers, json=json)
        except httpx.HTTPError as exc:
            raise LLMError(f"Could not reach {self.provider}: {exc.__class__.__name__}") from exc
        if resp.status_code != 200:
            raise _http_error(self.provider, resp)
        try:
            return resp.json()
        except ValueError as exc:
            raise LLMError(f"{self.provider} returned an invalid response") from exc


class GeminiClient(_HttpClient):
    provider = "Gemini"

    def generate(self, system, prompt, max_tokens=1024, temperature=0.2):
        if not config.GEMINI_API_KEY:
            raise LLMNotConfigured("GEMINI_API_KEY is not set in .env")
        models = [config.GEMINI_MODEL]
        if config.GEMINI_FALLBACK_MODEL and config.GEMINI_FALLBACK_MODEL != config.GEMINI_MODEL:
            models.append(config.GEMINI_FALLBACK_MODEL)
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            # headroom for "thinking" models, whose reasoning tokens count against this limit
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max(max_tokens, 1024) * 2},
        }
        for i, model in enumerate(models):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                data = self._post(url, headers={"x-goog-api-key": config.GEMINI_API_KEY}, json=body)
                break
            except LLMUnavailable:
                if i == len(models) - 1:  # no fallback left
                    raise
        block = (data.get("promptFeedback") or {}).get("blockReason")
        if block:
            raise LLMError(f"Gemini blocked the request ({block})")
        candidates = data.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        text = "".join(p.get("text", "") for p in parts).strip()
        if not text:
            reason = candidates[0].get("finishReason") if candidates else "no candidates"
            raise LLMError(f"Gemini returned no text ({reason})")
        return text


class GroqClient(_HttpClient):
    provider = "Groq"

    def generate(self, system, prompt, max_tokens=1024, temperature=0.2):
        if not config.GROQ_API_KEY:
            raise LLMNotConfigured("GROQ_API_KEY is not set in .env")
        data = self._post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {config.GROQ_API_KEY}"},
            json={
                "model": config.GROQ_MODEL, "temperature": temperature, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            },
        )
        try:
            text = data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, AttributeError) as exc:
            raise LLMError("Groq returned an unexpected response") from exc
        if not text:
            raise LLMError("Groq returned no text")
        return text


class OllamaClient(_HttpClient):
    provider = "Ollama"

    def generate(self, system, prompt, max_tokens=1024, temperature=0.2):
        data = self._post(
            f"{config.OLLAMA_HOST.rstrip('/')}/api/chat",
            headers={},
            json={
                "model": config.OLLAMA_MODEL, "stream": False,
                "options": {"temperature": temperature, "num_predict": max_tokens},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            },
        )
        text = ((data.get("message") or {}).get("content") or "").strip()
        if not text:
            raise LLMError("Ollama returned no text")
        return text


class AnthropicClient:
    provider = "Anthropic"

    def generate(self, system, prompt, max_tokens=1024, temperature=0.2):
        if not config.ANTHROPIC_API_KEY:
            raise LLMNotConfigured("ANTHROPIC_API_KEY is not set in .env")
        import anthropic

        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=config.LLM_TIMEOUT_SECONDS)
        try:
            msg = client.messages.create(
                model=config.ANTHROPIC_MODEL, max_tokens=max_tokens, temperature=temperature,
                system=system, messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.RateLimitError as exc:
            raise LLMRateLimited("Anthropic rate limit reached") from exc
        except anthropic.APIError as exc:
            raise LLMError(f"Anthropic error: {exc.__class__.__name__}") from exc
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
        if not text:
            raise LLMError("Anthropic returned no text")
        return text


_PROVIDERS = {"gemini": GeminiClient, "groq": GroqClient, "ollama": OllamaClient, "anthropic": AnthropicClient}


def get_llm_client() -> LLMClient:
    """FastAPI dependency (overridden with a fake model in tests)."""
    provider = _PROVIDERS.get(config.LLM_PROVIDER)
    if provider is None:
        return _Misconfigured(f"Unknown LLM_PROVIDER '{config.LLM_PROVIDER}'. Use one of: {', '.join(_PROVIDERS)}")
    return provider()


class _Misconfigured:
    """Fails at call time (inside the endpoint's error handling) rather than while resolving the dependency."""

    def __init__(self, message: str):
        self._message = message

    def generate(self, *args, **kwargs):
        raise LLMNotConfigured(self._message)
