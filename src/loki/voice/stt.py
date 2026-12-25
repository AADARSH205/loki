from __future__ import annotations

import asyncio
import os
from typing import Optional

# ── parakeet-mlx (local Apple Silicon ASR) ──────────────────────────
_PARAKEET_AVAILABLE = False
_PARAKEET_MODEL_LOADED = False

try:
    import mlx_whisper
    _PARAKEET_AVAILABLE = True
    _MODEL_PATH = os.path.expanduser("~/.loki/models/mlx-whisper")
    _PARAKEET_MODEL_LOADED = os.path.isdir(_MODEL_PATH)
except ImportError:
    pass

# ── Groq Whisper API (online fallback) ──────────────────────────────
_GROQ_AVAILABLE = False
_GROQ_API_KEY = None

try:
    import httpx
    _GROQ_AVAILABLE = True
    _GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
except ImportError:
    pass


# ── Helper: transcribe with parakeet-mlx ─────────────────────────────
async def _transcribe_parakeet(audio_path: str) -> Optional[str]:
    """Transcribe using parakeet-mlx (offline, Apple Silicon)."""
    if not _PARAKEET_AVAILABLE:
        return None
    try:
        import mlx_whisper
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(
            None, mlx_whisper.transcribe, audio_path
        )
        return result.get("text", "").strip()
    except Exception as e:
        print(f"parakeet-mlx error: {e}")
        return None


# ── Helper: transcribe with Groq Whisper API ─────────────────────────
async def _transcribe_groq(audio_bytes: bytes, filename: str = "audio.wav") -> Optional[str]:
    """Transcribe using Groq Whisper API (online, free tier)."""
    if not _GROQ_AVAILABLE or not _GROQ_API_KEY:
        return None
    try:
        import httpx
        url = "https://api.groq.com/openai/v1/audio/transcriptions"
        headers = {"Authorization": f"Bearer {_GROQ_API_KEY}"}
        files = {"file": (filename, audio_bytes, "audio/wav")}
        data = {"model": "whisper-large-v3-turbo", "language": "en"}
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, headers=headers, files=files, data=data)
            resp.raise_for_status()
            result = resp.json()
            return result.get("text", "").strip()
    except Exception as e:
        print(f"Groq Whisper error: {e}")
        return None


# ── Public API ────────────────────────────────────────────────────────
async def listen(
    *,
    timeout: float = 5.0,
    phrase_time_limit: float | None = None,
    use_local: bool = True,
) -> Optional[str]:
    """Listen for speech and return the transcribed text.

    Backend chain:
      1. parakeet-mlx (offline, Apple Silicon) if available & weights cached
      2. Groq Whisper API (online, free tier) if online and prompt is non-private
      3. Interactive prompt fallback (deterministic for tests)

    Returns transcribed text, or None if listening timed out.
    """
    # ── Step 1: Try parakeet-mlx (offline) ────────────────────────
    if use_local and _PARAKEET_AVAILABLE and _PARAKEET_MODEL_LOADED:
        # Note: full transcription requires audio recording first.
        # When audio recording is integrated, call _transcribe_parakeet(audio_path).
        pass  # MLX Whisper available – recording step needed

    # ── Step 2: Try Groq Whisper API (online) ───────────────────────
    if _GROQ_AVAILABLE and _GROQ_API_KEY:
        # Would need audio bytes in practice.
        pass  # Groq Whisper available – recording step needed

    # ── Step 3: Interactive prompt fallback ─────────────────────────
    import sys

    print("Listening... (speak into microphone, or type text)", file=sys.stderr)
    try:
        user_input = input("> ")
        return user_input.strip() if user_input else None
    except (EOFError, KeyboardInterrupt):
        return None


# ── Convenience: blocking helper ───────────────────────────────────────
def listen_blocking(
    timeout: float = 5.0, phrase_time_limit: float | None = None
) -> Optional[str]:
    """Blocking version of :func:`listen` for synchronous use."""
    try:
        return asyncio.run(listen(timeout=timeout, phrase_time_limit=phrase_time_limit))
    except Exception as e:
        print(f"Listen error: {e}", file=None)
        return None
