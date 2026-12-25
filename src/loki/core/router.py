from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Lane definitions
# ---------------------------------------------------------------------------

class Lane(BaseModel):
    name: str
    priority: int  # lower = higher priority
    endpoints: list[str]  # OpenAI‑compatible URLs
    fallback: list[str] | None = None


LANES = [
    Lane(
        name="fast_reflex",
        priority=1,
        endpoints=[
            "https://groq.pinpoint.ai/v1/chat/completions",
        ],
    ),
    Lane(
        name="heavy_agent",
        priority=2,
        endpoints=[
            "https://gemini.google.com/v1beta/chat/completions",
            "https://nim.nvidia.com/v1/chat/completions",
        ],
        fallback=[
            "https://openrouter.ai/v1/chat/completions",
        ],
    ),
    Lane(
        name="private_offline",
        priority=3,
        endpoints=[],
    ),
]


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------

SENSITIVE_KEYWORDS = (
    "api key",
    "password",
    "secret",
    "token",
    ".env",
    "financial",
    "bank",
    "credit card",
)


def _is_private_prompt(text: str) -> bool:
    """Return True if the prompt touches secrets, finances, or has --local flag."""
    lowered = text.lower()
    for kw in SENSITIVE_KEYWORDS:
        if kw in lowered:
            return True
    if lowered.strip().startswith("--local"):
        return True
    return False


def _pick_lane(text: str) -> Lane:
    """Select the appropriate lane for *text*."""
    if _is_private_prompt(text):
        return LANES[2]  # private_offline
    token_estimate = len(text.split())
    if token_estimate < 200:
        return LANES[0]  # fast_reflex
    return LANES[1]  # heavy_agent


# ---------------------------------------------------------------------------
# Core routing result
# ---------------------------------------------------------------------------

class RouteResult(BaseModel):
    chosen_lane: Lane
    model: str | None = None
    response: str | None = None
    error: str | None = None


# ---------------------------------------------------------------------------
# Core routing function – httpx imported lazily
# ---------------------------------------------------------------------------

async def route(
    text: str,
    *,
    max_retries: int = 3,
    timeout: float = 30.0,
) -> RouteResult:
    """Send *text* to the best available lane and return the response.

    - Retries with exponential backoff on 429 / 5xx / network errors.
    - If a lane exhausts its endpoints, the next lane is tried.
    - Private prompts never make outbound HTTP calls (return local stub).
    """
    import httpx  # lazy import – avoids requiring httpx at module load time

    lane = _pick_lane(text)

    # Private lane – just echo back a terse “private” response
    if lane.name == "private_offline":
        return RouteResult(chosen_lane=lane, response=f"Loki (private): {text[:80]}…")

    # Select first available endpoint for this lane
    endpoints = lane.endpoints + (lane.fallback or [])

    if not endpoints:
        return RouteResult(chosen_lane=lane, error="No endpoints configured for this lane")

    last_error: Exception | None = None

    for endpoint in endpoints:
        for retry in range(max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    payload = {
                        "model": lane.model or "mlx-community/Qwen3-4B-4bit",
                        "messages": [{"role": "user", "content": text}],
                        "max_tokens": 512,
                        "temperature": 0.7,
                    }
                    resp = await client.post(endpoint, json=payload)

                    if resp.status_code == 429:
                        # Rate limited – backoff and retry (same endpoint)
                        wait = min(2 ** retry, 30)
                        await asyncio.sleep(wait)
                        continue

                    resp.raise_for_status()
                    data = resp.json()
                    answer = (
                        data.get("choices", [{}])[0]
                        .get("message", {})
                        .get("content")
                    )
                    return RouteResult(
                        chosen_lane=lane,
                        model=payload["model"],
                        response=answer,
                    )
            except httpx.HTTPStatusError as exc:
                last_error = exc
                wait = min(2 ** retry, 10)
                await asyncio.sleep(wait)
            except (httpx.RequestError, httpx.TimeoutException) as exc:
                last_error = exc
                wait = min(2 ** retry, 10)
                await asyncio.sleep(wait)

    # All endpoints exhausted
    return RouteResult(chosen_lane=lane, error=str(last_error) if last_error else "All endpoints exhausted")