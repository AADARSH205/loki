from __future__ import annotations

import asyncio
import os
import subprocess
from pathlib import Path
from typing import Optional

# ── kokoro-onnx (local TTS, British male voice) ─────────────────────
_KOKORA_AVAILABLE = False
_KOKORA = None

try:
    import kokoro_onnx
    _KOKORA_AVAILABLE = True
    _MODEL_PATH = os.path.expanduser("~/.loki/models/kokoro-onnx")
    if os.path.isdir(_MODEL_PATH):
        _KOKORA = kokoro_onnx.KokoroMML(_MODEL_PATH, "v1_1")
    else:
        _KOKORA_AVAILABLE = False
except ImportError:
    pass

# ── macOS say subprocess fallback ─────────────────────────────────────


def _say_fallback(text: str, voice: str = "Daniel", rate: int = 195) -> None:
    """Fall back to native macOS say command."""
    try:
        subprocess.run(
            ["say", "-v", voice, "-r", str(rate), text],
            check=True,
            capture_output=True,
        )
    except FileNotFoundError:
        pass  # say should always exist on macOS


# ── Public API ────────────────────────────────────────────────────────
async def say(text: str, *, voice: Optional[str] = None) -> None:
    """Speak *text* out loud using the best available TTS backend.

    Backend chain:
      1. kokoro-onnx (British male voice `bm_daniel`, ~80 MB quantized) if installed
      2. Native macOS `say -v Daniel -r 195` subprocess (zero dependencies)

    Parameters
    ----------
    text : str
        The text to speak.
    voice : Optional[str]
        Optional voice name. Ignored for kokoro-onnx; used only for `say` fallback.
    """
    # ── Step 1: Try kokoro-onnx ────────────────────────────────────
    if _KOKORA_AVAILABLE and _KOKORA is not None:
        try:
            loop = asyncio.get_event_loop()
            sample_rate, audio_data = await loop.run_in_executor(
                None, _KOKORA, text, voice or "bm_daniel"
            )
            # Play audio using sounddevice
            import sounddevice as sd

            await loop.run_in_executor(None, sd.play, audio_data, samplerate=sample_rate)
            await loop.run_in_executor(None, sd.wait)
            return
        except Exception as e:
            print(f"kokoro-onnx error: {e}, falling back to say...")

    # ── Step 2: Native macOS say fallback ───────────────────────────
    _say_fallback(text, voice or "Daniel", 195)


# ── Convenience: blocking helper ───────────────────────────────────────
def say_blocking(text: str, *, voice: Optional[str] = None) -> None:
    """Blocking version of :func:`say` for synchronous use."""
    try:
        if _KOKORA_AVAILABLE and _KOKORA is not None:
            import sounddevice as sd

            sample_rate, audio_data = _KOKORA(text, voice or "bm_daniel")
            sd.play(audio_data, samplerate=sample_rate)
            sd.wait()
        else:
            _say_fallback(text, voice or "Daniel", 195)
    except Exception as e:
        print(f"TTS error: {e}")
        _say_fallback(text, voice or "Daniel", 195)
