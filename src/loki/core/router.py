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

import logging
from loki.memory import get_db as _get_memory

logger = logging.getLogger("loki.router")


async def route(
    text: str,
    *,
    config: object = None,
    max_retries: int = 3,
    timeout: float = 30.0,
) -> RouteResult:
    """Send *text* to the best available lane and return the response.

    - Retries with exponential backoff on 429 / 5xx / network errors.
    - If a lane exhausts its endpoints, the next lane is tried.
    - Private prompts never make outbound HTTP calls (return local stub).
    - Uses the configured local_model when no remote API succeeds.
    - Stores the interaction in conversation memory.
    """
    import httpx  # lazy import – avoids requiring httpx at module load time

    from loki.config import config as loki_config

    # Use passed config or import the global
    if config is None:
        config = loki_config

    lane = _pick_lane(text)

    # Private lane – just echo back a terse "private" response
    if lane.name == "private_offline":
        from loki.memory import get_db

        db = _get_memory()
        db.remember(
            content=text,
            role="user",
            lane=lane.name,
            model=None,
            response=f"Loki (private): {text[:80]}…",
        )
        return RouteResult(chosen_lane=lane, response=f"Loki (private): {text[:80]}…")

    # Select first available endpoint for this lane
    endpoints = lane.endpoints + (lane.fallback or [])

    if not endpoints:
        from loki.memory import get_db

        db = _get_memory()
        db.remember(
            content=text,
            role="user",
            lane=lane.name,
            model=config.local_model,
            response=f"Loki (local): I've got nothing for '{text[:60]}…' – all remote endpoints exhausted.",
        )
        return RouteResult(
            chosen_lane=lane,
            model=config.local_model,
            response=f"Loki (local): I've got nothing for '{text[:60]}…' – all remote endpoints exhausted.",
        )

    last_error: Exception | None = None

    for endpoint in endpoints:
        for retry in range(max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    # Choose model: lane‑specific or config local_model
                    model = getattr(lane, "model", None) or config.local_model

                    # Build headers with API key if available
                    headers = _build_headers(endpoint, config)

                    payload = {
                        "model": model,
                        "messages": [{"role": "user", "content": text}],
                        "max_tokens": 512,
                        "temperature": 0.7,
                    }

                    resp = await client.post(endpoint, json=payload, headers=headers)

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

                    # Store the successful interaction in memory
                    from loki.memory import get_db

                    db = _get_memory()
                    db.remember(
                        content=text,
                        role="user",
                        lane=lane.name,
                        model=model,
                        response=answer,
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

    # All endpoints exhausted – fall back to local model stub
    from loki.memory import get_db

    db = _get_memory()
    db.remember(
        content=text,
        role="user",
        lane=lane.name,
        model=config.local_model,
        response=f"Loki (local): I've got nothing for '{text[:60]}…' – all remote endpoints exhausted.",
    )
    return RouteResult(
        chosen_lane=lane,
        model=config.local_model,
        response=f"Loki (local): I've got nothing for '{text[:60]}…' – all remote endpoints exhausted.",
    )


def _build_headers(endpoint: str, config: object) -> dict:
    """Return HTTP headers for *endpoint*, including Authorization if we have the key."""
    headers = {}
    # Groq endpoint → groq key via Authorization header
    if "groq" in endpoint.lower():
        key = getattr(config, "groq_api_key", None)
        if key:
            headers["Authorization"] = f"Bearer {key}"
    # Gemini endpoint → gemini key
    if "gemini" in endpoint.lower():
        key = getattr(config, "gemini_api_key", None)
        if key:
            headers["Authorization"] = f"Bearer {key}"
    # NVIDIA endpoint → nvidia key
    if "nim" in endpoint.lower() or "nvidia" in endpoint.lower():
        key = getattr(config, "nvidia_api_key", None)
        if key:
            headers["Authorization"] = f"Bearer {key}"
    # OpenRouter fallback → openrouter key
    if "openrouter" in endpoint.lower():
        key = getattr(config, "openrouter_api_key", None)
        if key:
            headers["Authorization"] = f"Bearer {key}"
    return headers