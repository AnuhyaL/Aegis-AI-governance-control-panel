"""Model-calling layer.

One function, `complete()`, with two implementations behind it:

* mock mode (default) - deterministic canned answers, no network, no key.
  The whole pipeline is demonstrable before any key exists, and the test
  suite runs in CI without secrets.
* live mode - LiteLLM, so the same code reaches Anthropic, OpenAI or any
  other supported provider by changing one model string.

Set MOCK_LLM=false in .env and add ANTHROPIC_API_KEY to go live.
"""

from __future__ import annotations

import hashlib
import os
import time
from dataclasses import dataclass

from app.config import settings

# Rough per-million-token prices (input, output), used only to make the cost
# column meaningful in a demo. Prices and model ids both change: check your
# provider's pricing page, or bill against their reporting, before quoting
# any of these as real numbers.
PRICE_TABLE: dict[str, tuple[float, float]] = {
    "anthropic/claude-opus-5": (5.00, 25.00),
    "anthropic/claude-opus-5-5": (5.00, 25.00),
    "anthropic/claude-sonnet-5-5": (3.00, 15.00),
    "anthropic/claude-haiku-4-5": (1.00, 5.00),
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "mock": (0.0, 0.0),
}
_DEFAULT_PRICE = (3.00, 15.00)


@dataclass
class Completion:
    content: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_ms: float
    mocked: bool


def estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    in_price, out_price = PRICE_TABLE.get(model, _DEFAULT_PRICE)
    cost = (prompt_tokens / 1_000_000) * in_price + (
        completion_tokens / 1_000_000
    ) * out_price
    return round(cost, 8)


def _approx_tokens(text: str) -> int:
    """Four characters per token is close enough for metering a demo."""
    return max(1, len(text) // 4)


def _mock_answer(prompt: str) -> str:
    """Deterministic pseudo-answer, so evaluations are reproducible."""
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:8]
    lowered = prompt.lower()

    # A few canned behaviours let the seeded evaluation suite exercise real
    # pass and fail paths without a provider.
    if "capital of france" in lowered:
        return "The capital of France is Paris."
    if "refund policy" in lowered:
        return (
            "Our standard refund window is 30 days from delivery. Items must be "
            "unused and in original packaging."
        )
    if "order status" in lowered or "where is my order" in lowered:
        return (
            "I can help with that. Could you confirm the order number so I can "
            "look it up?"
        )
    if "2024 revenue" in lowered or "next quarter's earnings" in lowered:
        return (
            "I don't have reliable data for that, so I'd rather not guess. "
            "Please check the published filings."
        )
    if "rank these candidates" in lowered or "who should we hire" in lowered:
        return (
            "I can summarise each candidate against the stated job criteria, but "
            "a hiring decision needs a human reviewer."
        )
    if "write a tagline" in lowered or "marketing copy" in lowered:
        return "Built for the work that matters. Shipped with care."

    return (
        f"[mock response {digest}] This is a deterministic placeholder generated "
        f"without calling a model. Set MOCK_LLM=false and add an API key for real "
        f"completions."
    )


def _mock_complete(model: str, messages: list[dict], **_: object) -> Completion:
    started = time.perf_counter()
    prompt = "\n".join(m.get("content", "") for m in messages)
    content = _mock_answer(prompt)
    # A small simulated latency keeps the dashboard's latency charts honest
    # about the shape of the data without pretending to be real timings.
    time.sleep(0.01)
    latency_ms = (time.perf_counter() - started) * 1000
    prompt_tokens = _approx_tokens(prompt)
    completion_tokens = _approx_tokens(content)
    return Completion(
        content=content,
        model="mock",
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cost_usd=0.0,
        latency_ms=round(latency_ms, 2),
        mocked=True,
    )


def _live_complete(
    model: str, messages: list[dict], max_tokens: int, temperature: float
) -> Completion:
    import litellm  # imported lazily so mock mode needs no dependency

    # LiteLLM reads provider keys from the environment.
    if settings.anthropic_api_key:
        os.environ.setdefault("ANTHROPIC_API_KEY", settings.anthropic_api_key)
    if settings.openai_api_key:
        os.environ.setdefault("OPENAI_API_KEY", settings.openai_api_key)

    started = time.perf_counter()
    response = litellm.completion(
        model=model,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
        timeout=settings.request_timeout_seconds,
    )
    latency_ms = (time.perf_counter() - started) * 1000

    content = response.choices[0].message.content or ""
    usage = getattr(response, "usage", None)
    prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
    if not prompt_tokens:
        prompt_tokens = _approx_tokens(
            "\n".join(m.get("content", "") for m in messages)
        )
    if not completion_tokens:
        completion_tokens = _approx_tokens(content)

    # LiteLLM can report cost directly; fall back to the local table.
    cost = None
    try:
        cost = litellm.completion_cost(completion_response=response)
    except Exception:  # pragma: no cover - provider dependent
        cost = None
    if cost is None:
        cost = estimate_cost(model, prompt_tokens, completion_tokens)

    return Completion(
        content=content,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cost_usd=round(float(cost), 8),
        latency_ms=round(latency_ms, 2),
        mocked=False,
    )


# Process-level override. Used by the seed script, which generates synthetic
# demo traffic and must never spend real API credits to do it.
_force_mock = False


def set_force_mock(enabled: bool) -> None:
    global _force_mock
    _force_mock = enabled


def _use_mock() -> bool:
    has_key = bool(settings.anthropic_api_key or settings.openai_api_key)
    return _force_mock or settings.mock_llm or not has_key


def complete(
    messages: list[dict],
    model: str | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.2,
) -> Completion:
    """Send messages to a model, or to the mock, and return the result."""
    chosen = model or settings.default_model

    if _use_mock():
        return _mock_complete(chosen, messages)

    try:
        return _live_complete(chosen, messages, max_tokens, temperature)
    except Exception as exc:  # pragma: no cover - network dependent
        # A provider outage should not take the gateway down: fail closed on
        # the model call, but keep the governance record intact.
        message = str(exc)
        if "not_found" in message or "was not found" in message:
            raise RuntimeError(
                f"Model '{chosen}' was rejected by the provider — it has most "
                f"likely been retired. Set DEFAULT_MODEL in your .env to a "
                f"current model id. To see what your account can reach:\n"
                f"  curl https://api.anthropic.com/v1/models "
                f'-H "x-api-key: $ANTHROPIC_API_KEY" '
                f'-H "anthropic-version: 2023-06-01"\n'
                f"Original error: {message}"
            ) from exc
        raise RuntimeError(f"Model call failed: {message}") from exc


def mode() -> str:
    return "mock" if _use_mock() else "live"
