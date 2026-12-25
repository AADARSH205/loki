from __future__ import annotations

import asyncio
from typing import Optional


async def listen(
    *, timeout: float = 5.0, phrase_time_limit: float | None = None
) -> Optional[str]:
    """Listen for speech and return the transcribed text.

    On macOS this currently falls back to a simple interactive prompt,
    since real-time microphone transcription requires additional
    configuration (e.g. MLX Whisper, PortaSpeech, or ``rec`` from
    SoX).

    Returns transcribed text, or ``None`` if listening timed out.
    """
    # ------------------------------------------------------------------
    # Try MLX Whisper if available (offline, privacy-first)
    # ------------------------------------------------------------------
    try:
        import mlx_whisper  # type: ignore
        # In a real implementation we'd record audio first, then transcribe.
        # For now we just return None to indicate MLX Whisper is available
        # but we need an audio recording step.
        return None  # MLX Whisper available – recording step needed
    except ImportError:
        pass

    # ------------------------------------------------------------------
    # Fallback: prompt user interactively (deterministic for tests)
    # ------------------------------------------------------------------
    import sys

    print("Listening... (speak into microphone, or type text)", file=sys.stderr)
    try:
        user_input = input("> ")
        return user_input.strip() if user_input else None
    except (EOFError, KeyboardInterrupt):
        return None


# ---------------------------------------------------------------------------
# Convenience: blocking helper
# ---------------------------------------------------------------------------

def listen_blocking(
    timeout: float = 5.0, phrase_time_limit: float | None = None
) -> Optional[str]:
    """Blocking version of :func:`listen` for synchronous use."""
    try:
        return asyncio.run(listen(timeout=timeout, phrase_time_limit=phrase_time_limit))
    except Exception as e:
        print(f"Listen error: {e}", file=None)
        return None