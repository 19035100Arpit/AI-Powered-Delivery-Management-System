"""LLM client factory (Section 10).

Nothing provider-specific: one OpenAI-compatible client pointed at
LLM_BASE_URL with LLM_API_KEY, model name from LLM_MODEL. Any gateway that
speaks the OpenAI protocol works (the platform's own gateway in dev).
"""
from functools import lru_cache

from openai import OpenAI

from ..config import settings


@lru_cache(maxsize=1)
def _client_for_config(base_url: str | None, api_key: str) -> OpenAI:
    return OpenAI(base_url=base_url, api_key=api_key)


def get_client() -> OpenAI:
    """Build the OpenAI-compatible client from env config.

    Raises nothing here — callers decide how to surface a missing config
    (routers/ai.py returns a friendly "not configured" message).
    """
    return _client_for_config(
        settings.llm_base_url or None,
        settings.llm_api_key or "not-set",
    )


def llm_configured() -> bool:
    """True when base URL + model are set (a chat request can be attempted)."""
    return bool(settings.llm_base_url and settings.llm_model)


def chat_completion(messages: list[dict], tools: list[dict] | None = None):
    """One chat-completion call with tool schemas.

    HTTP 429 (rate limit) is retried ONCE after a short delay; anything
    else propagates to the caller (agent_loop maps it to a friendly string).
    """
    import time

    client = get_client()
    kwargs: dict = {
        "model": settings.llm_model,
        "messages": messages,
    }
    if tools:
        kwargs["tools"] = tools

    try:
        return client.chat.completions.create(**kwargs)
    except Exception as exc:  # noqa: BLE001 — inspect, then decide
        # The OpenAI SDK raises nested exceptions; a rate limit shows up as
        # a 429 status anywhere in the chain.
        if "429" in str(exc):
            time.sleep(1.5)  # brief backoff, ONE retry
            return client.chat.completions.create(**kwargs)
        raise
