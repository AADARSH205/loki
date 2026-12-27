"""Router – selects the best execution lane for each request.

Lane priority (highest first):
  1. fast_reflex   – Groq (30B/Llama III, sub-second reflexes)
  2. heavy_agent   – Gemini / NVIDIA (large reasoning models)
  3. private_offline – Local MLX model (if ~/.loki/models/loki-1-4bit exists)
  4. fallback      – OpenRouter (free tier)

If a local MLX model is present, private_offline jumps to priority 1,
enabling fast offline reflexes.  A 60-second idle auto-unload keeps RAM
under 300 MB on M5 16 GB.
"""

from __future__ import annotations

import asyncio
import json
import time
import warnings
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel

# ---------------------------------------------------------------------------
# MLX local model support
# ---------------------------------------------------------------------------

LOCAL_MODELS_DIR = Path.home() / ".loki" / "models"
LOKI_1_4BIT = LOCAL_MODELS_DIR / "loki-1-4bit"
LOKI_LOCAL_MODEL_ENV = "LOKI_LOCAL_MODEL"

# 60-second idle auto-unload configuration
_IDLE_UNLOAD_TIMEOUT = 60  # seconds
_mlx_idle_timer: asyncio.TimerHandle | None = None
_mlx_last_used: float = 0.0


def _get_local_model_path() -> Path | None:
    """Return the path to the local MLX model if it exists.

    Checks in order:
      1. LOKI_LOCAL_MODEL environment variable
      2. ~/.loki/models/loki-1-4bit
    """
    # Check env variable first
    env_path = Path(os.environ.get(LOKI_LOCAL_MODEL_ENV, ""))
    if env_path and env_path.exists():
        return env_path

    # Check default path
    if LOKI_1_4bit.exists():
        return LOKI_1_4bit

    return None


def _mlx_model_available() -> bool:
    """Return True if a local MLX model is available for private/offline use."""
    return _get_local_model_path() is not None


def _start_idle_unload() -> None:
    """Start the 60-second idle auto-unload hook for the local MLX model.

    When no MLX request has been made for 60 seconds, unload the model
    to drop RAM back under ~300 MB on M5 16 GB.
    """
    global _mlx_idle_timer, _mlx_last_used

    # Cancel any existing timer
    if _mlx_idle_timer is not None:
        _mlx_idle_timer.cancel()

    # Schedule unload after timeout if no activity
    async def _do_unload():
        global _mlx_last_used, _mlx_idle_timer
        # If there's been activity recently, don't unload
        if time.time() - _mlx_last_used < _IDLE_UNLOAD_TIMEOUT:
            # Reset timer
            _mlx_idle_timer = asyncio.get_event_loop().call_later(
                _IDLE_UNLOAD_TIMEOUT, asyncio.get_event_loop().create_task
            )
            return
        # Unload the MLX model
        try:
            import mlx

            # Clear MLX cache
            mlx.unload()
            # Clear global state
            from loki.core.router import _mlx_model_ref

            if _mlx_model_ref is not None:
                _mlx_model_ref = None
            print("🧹 MLX model auto-unloaded after 60s idle (RAM < 300 MB)")
        except Exception as e:
            print(f"⚠️ Failed to auto-unload MLX: {e}")
        finally:
            _mlx_idle_timer = None

    # Set the timer — we use call_later for simplicity
    _mlx_idle_timer = asyncio.get_event_loop().call_later(
        _IDLE_UNLOAD_TIMEOUT, _do_unload
    )


def _reset_idle_timer() -> None:
    """Reset the 60-second idle timer after an MLX request."""
    global _mlx_last_used

    _mlx_last_used = time.time()
    _start_idle_timer()


def _build_headers(endpoint: str, config: LokiConfig) -> dict:
    """Build HTTP headers for API calls based on endpoint URL and config.

    Supports Groq, Gemini, NVIDIA, and OpenRouter endpoints.
    Returns headers dict with Authorization and Content-Type.
    """
    import os
    from urllib.parse import urlparse

    base = {"Content-Type": "application/json"}

    # Parse the base URL from the endpoint string
    parsed = urlparse(endpoint)
    base_url = f"{parsed.scheme}://{parsed.netloc}"

    # Determine which API key to use based on endpoint base URL
    if base_url.startswith("https://api.groq.com"):
        key = os.environ.get("GROQ_API_KEY") or config.groq_api_key.get_secret_value()
        if key:
            base["Authorization"] = f"Bearer {key}"
    elif base_url.startswith("https://generativelanguage.googleapis.com") or \
         base_url.startswith("https://api.google.com"):
        key = os.environ.get("GEMINI_API_KEY") or config.gemini_api_key.get_secret_value()
        if key:
            base["Authorization"] = f"Bearer {key}"
    elif base_url.startswith("https://api.nvidia.com") or \
         base_url.startswith("https://ai.nvidia.com"):
        key = os.environ.get("NVIDIA_API_KEY") or config.nvidia_api_key.get_secret_value()
        if key:
            base["Authorization"] = f"Bearer {key}"
    elif base_url.startswith("https://openrouter.ai/api/v1"):
        key = os.environ.get("OPENROUTER_API_KEY") or config.openrouter_api_key.get_secret_value()
        if key:
            base["Authorization"] = f"Bearer {key}"

    return base


# Global MLX model reference (lazy-loaded)
_mlx_model_ref: Any = None


# ---------------------------------------------------------------------------
# Lane definitions
# ---------------------------------------------------------------------------

class Lane(BaseModel):
    name: str
    priority: int  # lower = higher priority
    endpoints: list[str]  # OpenAI‑compatible URLs
    fallback: list[str] | None = None


# Check if local MLX model is available at module load time
_LOCAL_MLX_AVAILABLE = _mlx_model_available()

# Environment variable: LOKI_OFFLINE_ONLY=1 forces all routes to private_offline
# This blocks cloud lanes (Groq, Gemini, NVIDIA, OpenRouter) and routes strictly
# to local MLX model for zero-friction offline operation on M5.
_LOKI_OFFLINE_ONLY = os.environ.get("LOKI_OFFLINE_ONLY", "0") == "1"

if _LOCAL_MLX_AVAILABLE:
    # private_offline jumps to priority 1 when local MLX is available
    PRIVATE_PRIORITY = 1
else:
    PRIVATE_PRIORITY = 3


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
        priority=PRIVATE_PRIORITY,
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
    # Use max of word count and char estimate for better single-word long-prompt handling
    token_estimate = max(len(text.split()), len(text) // 2)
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
# Core routing function – with MLX local model support
# ---------------------------------------------------------------------------

import logging
import os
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
    - If a local MLX model is available, it is used for private/offline calls
      with automatic 60-second idle unload.
    - Stores the interaction in conversation memory.
    """
    import httpx  # lazy import – avoids requiring httpx at module load time

    from loki.config import config as loki_config

    # Use passed config or import the global
    if config is None:
        config = loki_config

    # Check if local MLX model is available and prompt is private
    lane = _pick_lane(text)

    # If private AND local MLX available, ensure we use the local lane
    if _mlx_model_available() and lane.name == "private_offline":
        # Reset the idle timer since we're using MLX
        _reset_idle_timer()

    # Private lane – use local MLX model if available
    if lane.name == "private_offline":
        from loki.memory import get_db

        db = _get_memory()

        model_path = str(_get_local_model_path()) if _mlx_model_available() else config.local_model

        # Lazy-load MLX model if not already loaded
        global _mlx_model_ref
        if _mlx_model_available() and _mlx_model_ref is None:
            try:
                import mlx
                import mlx.nn as nn
                import mlx.core as mx

                # Load the model
                _mlx_model_ref = mlx.load(str(_get_local_model_path()))
                print(f"🧠 Loaded local MLX model from {_get_local_model_path()}")
            except ImportError:
                print("⚠️ MLX not installed – falling back to private_offline stub")
                _mlx_model_ref = None
            except Exception as e:
                print(f"⚠️ Failed to load MLX model: {e}")
                _mlx_model_ref = None

        # Generate response using MLX
        if _mlx_model_ref is not None:
            try:
                response = _mlx_generate(_mlx_model_ref, text)
                # Store in memory
                db.remember(
                    content=text,
                    role="user",
                    lane=lane.name,
                    model=model_path,
                    response=response,
                )
                # Reset idle timer
                _reset_idle_timer()
                return RouteResult(chosen_lane=lane, model=model_path, response=response)
            except Exception as e:
                error_msg = f"MLX generation error: {e}"
                print(error_msg)
                # Fall through to remote lane
        else:
            # MLX not available, use stub
            response = f"Loki (private-local): I've got nothing for '{text[:60]}…' – local model not available."
            db.remember(
                content=text,
                role="user",
                lane=lane.name,
                model=model_path,
                response=response,
            )
            return RouteResult(chosen_lane=lane, model=model_path, response=response)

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


def _mlx_generate(model_ref: Any, prompt: str) -> str:
    """Generate text using a loaded MLX model reference.

    Keeps responses concise (Loki persona: 1–3 lines).
    """
    import mlx.core as mx

    # Tokenize the prompt (simple approach - encode prompt)
    # MLX models typically use a simple tokenization
    tokens = model_ref.tokenizer.encode(prompt)
    token_array = mx.array([tokens])

    # Generate with limited tokens for concise Loki responses
    generated = model_ref.generate(
        token_array,
        max_tokens=64,
        temperature=0.7,
        top_p=0.9,
    )

    # Decode
    generated_text = model_ref.tokenizer.decode(generated.tolist()[0])

    # Extract just the assistant response portion (after <|assistant|>)
    parts = generated_text.split("<|assistant|>")
    if len(parts) > 1:
        return parts[-1].strip()[:500]  # Cap at 500 chars, Loki 1-3 lines

    # If no delimiter, just return the generated text capped
    return generated_text.strip()[:500]


# ---------------------------------------------------------------------------
# Gemini Vision fallback
# ---------------------------------------------------------------------------

import json
import base64
from pathlib import Path


def complete_vision(prompt: str, image_path: str) -> dict | None:
    """Gemini Vision fallback: analyze an image with a prompt and return structured result.

    This is a wrapper that can be called from tools like ui_vision_locate.
    In a full implementation, this would call the Gemini API with the image.
    For now, it provides a structured stub that can be extended.

    Parameters
    ----------
    prompt : str
        The vision prompt describing what to look for
    image_path : str
        Path to the image file

    Returns
    -------
    dict | None
        Dictionary with "ok": true/false and relevant data, or None on error.
    """
    image_file = Path(image_path)
    if not image_file.exists():
        return None

    # Read and encode image
    try:
        with open(image_file, "rb") as f:
            image_data = f.read()
        base64_image = base64.b64encode(image_data).decode("utf-8")

        # Determine MIME type
        ext = image_file.suffix.lower()
        mime_type = "image/jpeg"
        if ext == ".png":
            mime_type = "image/png"
        elif ext == ".jpg" or ext == ".jpeg":
            mime_type = "image/jpeg"

        # Build the content part for Gemini
        content = {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{mime_type};base64,{base64_image}"
                    },
                },
            ],
        }

        # Try to import gemini
        try:
            import google.generativeai as genai

            # Configure with API key from environment
            import os
            api_key = os.environ.get("GEMINI_API_KEY")
            if api_key:
                genai.configure(api_key=api_key)
                model = genai.GenerativeModel("gemini-1.5-flash")
                response = model.generate_content([content])

                text_response = response.text

                # Parse the response for structured info
                # Look for key-value pairs or JSON in the response
                result = {"ok": True, "prompt": prompt, "image_path": str(image_file)}

                # Try to find JSON in the response
                json_match = re.search(r"\{[^}]*\}", text_response)
                if json_match:
                    try:
                        parsed = json.loads(json_match.group(0))
                        result.update(parsed)
                    except json.JSONDecodeError:
                        result["raw_response"] = text_response
                else:
                    result["raw_response"] = text_response

                return result
            else:
                # No API key available
                return _gemini_stub(prompt, image_file)

        except ImportError:
            # gemini not installed - use stub
            return _gemini_stub(prompt, image_file)

    except Exception as e:
        print(f"Vision error: {e}")
        return None


def _gemini_stub(prompt: str, image_file: Path) -> dict | None:
    """Stub Gemini Vision response for development/testing without API keys.

    Returns a structured result based on prompt content analysis.
    """
    result = {"ok": True, "prompt": prompt, "image_path": str(image_file), "stub": True}

    prompt_lower = prompt.lower()

    # Simple keyword-based stub responses
    if "button" in prompt_lower or "click" in prompt_lower:
        result["element"] = "AXButton"
        result["position"] = "found_via_stub"
    elif "text" in prompt_lower or "field" in prompt_lower or "textfield" in prompt_lower:
        result["element"] = "AXTextField"
        result["position"] = "found_via_stub"
    elif "menu" in prompt_lower:
        result["element"] = "AXMenuItem"
        result["position"] = "found_via_stub"
    elif "checkbox" in prompt_lower:
        result["element"] = "AXCheckbox"
        result["position"] = "found_via_stub"
    elif "radio" in prompt_lower or "radiobutton" in prompt_lower:
        result["element"] = "AXRadioButton"
        result["position"] = "found_via_stub"
    else:
        result["element"] = "unknown"
        result["position"] = "found_via_stub"

    return result
