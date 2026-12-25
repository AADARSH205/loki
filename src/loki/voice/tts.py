from __future__ import annotations

import subprocess
import asyncio
from pathlib import Path
from typing import Optional


async def say(text: str, *, voice: Optional[str] = None) -> None:
    """Speak *text* macOS-style using ``say`` command.

    Uses the built-in ``say`` utility (zero external dependencies).
    Can optionally specify a voice (e.g. "Samantha", "Alex", "Karen").

    Example::
        >>> await say("Hello, world!")
        >>> await say("Good morning", voice="Samantha")
    """
    # Build the osascript command
    if voice:
        # Use say-with-voice via osascript
        cmd = [
            "osascript",
            "-e",
            f'say "{text}" using "{voice}"',
        ]
    else:
        cmd = ["say", text]

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        await proc.wait()
    except FileNotFoundError:
        # Fallback: print if say is not available (shouldn't happen on macOS)
        print(f"[TTS] {text}")


def say_blocking(text: str, *, voice: Optional[str] = None) -> None:
    """Blocking version of :func:`say` for synchronous use."""
    try:
        if voice:
            subprocess.run(
                ["osascript", "-e", f'say "{text}" using "{voice}"'],
                check=True,
                capture_output=True,
            )
        else:
            subprocess.run(["say", text], check=True, capture_output=True)
    except FileNotFoundError:
        print(f"[TTS] {text}")