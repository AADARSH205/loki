from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from .config import config, add_preference
from .core.daemon import get_daemon, reset_daemon


def doctor_cmd() -> int:
    """Entry point for ``loki doctor``."""
    from .doctor import doctor
    return doctor()


def prefs_show() -> int:
    """Show current preferences stored in ~/.loki/PREFERENCES.md."""
    pref_file = Path.home() / ".loki" / "PREFERENCES.md"
    if pref_file.exists():
        print(pref_file.read_text(), end="")
    else:
        print("No preferences file yet.", file=sys.stderr)
    return 0


def prefs_add(key: str, value: str) -> int:
    """Add a new preference: ``loki prefs add \"Never do X\" \"always do Y\"``."""
    add_preference(key, value)
    print(f"Preference added: {key}: {value}")
    return 0


async def _ensure_daemon() -> None:
    """Ensure the daemon is running, starting it if needed."""
    global _daemon  # noqa: PLC0422
    try:
        daemon = await get_daemon()
    except Exception:
        _daemon = Daemon()
        await _daemon.start()


def daemon_start() -> int:
    """Start the Loki daemon (runs in background)."""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(get_daemon())
        finally:
            loop.close()
        print("Loki daemon started.")
    except Exception as e:
        print(f"Failed to start daemon: {e}", file=sys.stderr)
        return 1
    return 0


def daemon_stop() -> int:
    """Stop the Loki daemon."""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(get_daemon())
        finally:
            loop.close()
        print("Loki daemon stop not yet fully implemented; use Ctrl‑C to terminate.")
    except Exception as e:
        print(f"Daemon stop error: {e}", file=sys.stderr)
        return 1
    return 0


def daemon_status() -> int:
    """Report the current daemon state."""
    socket_path = Path.home() / ".loki" / "loki.sock"
    if socket_path.exists():
        print("Loki daemon is running (socket present).")
    else:
        print("Loki daemon is not running.")
    return 0


async def _send_to_daemon(text: str) -> str:
    """Send *text* to the running daemon via unix socket and return the response chunk."""
    daemon = await get_daemon()
    reader, writer = await asyncio.open_unix_connection(
        path=str(daemon.socket_path)
    )
    # Send input message
    msg = json.dumps({"type": "input", "text": text, "context": {}}) + "\n"
    writer.write(msg.encode())
    await writer.drain()

    # Read response sequence: status/listen → status/think → speak → status/idle
    chunk = ""
    try:
        for _ in range(4):  # expect exactly 4 response lines
            raw = await asyncio.wait_for(reader.readline(), timeout=5.0)
            msg = json.loads(raw.decode().strip())
            if msg.get("type") == "speak":
                chunk = msg.get("chunk", "")
            elif msg.get("type") == "status" and not chunk:
                # first status, continue reading
                pass
    except Exception as e:
        print(f"Daemon communication error: {e}", file=sys.stderr)
    finally:
        writer.close()
        await writer.wait_closed()
    return chunk


async def _route_through_llm(text: str) -> str:
    """Route *text* through the LLM router and return the model's response."""
    from loki.core.router import route

    result = await route(text, config=config)

    if result.error:
        return f"Loki (error): {result.error}"
    if result.response:
        return f"Loki: {result.response}"
    return f"Loki (fallback): I heard '{text}' but got no response."


def prompt_cmd(text: str | None = None) -> int:
    """Chat prompt – route text through the LLM router and print the response.

    If *text* is given via command‑line, send it to the LLM router and print
    the model's response. Otherwise fall back to an interactive input loop
    (limited).
    """
    if text is None:
        # Interactive mode – just echo for now
        user = input("Loki> ")
        if not user.strip():
            print("Please say something.", file=sys.stderr)
            return 1
        print(f"Loki heard: {user}")
        return 0

    # Non‑interactive: use LLM router (daemon integration coming later)
    try:
        chunk = asyncio.run(_route_through_llm(text))
        print(chunk)
    except Exception as exc:
        print(f"LLM routing error: {exc}", file=sys.stderr)
        print(f"Loki heard: {text}")
    return 0


def main() -> None:
    """CLI entrypoint – dispatched by `uv run loki <subcommand>`."""
    if len(sys.argv) < 2:
        print(
            "Usage: loki <doctor|prefs show|prefs add KEY VALUE|prompt [TEXT]|start|stop|status>",
            file=sys.stderr,
        )
        sys.exit(1)

    command = sys.argv[1]

    if command == "doctor":
        sys.exit(doctor_cmd())
    elif command == "prefs":
        if len(sys.argv) < 3:
            print("Usage: loki prefs <show|add KEY VALUE>", file=sys.stderr)
            sys.exit(1)
        sub = sys.argv[2]
        if sub == "show":
            sys.exit(prefs_show())
        elif sub == "add":
            if len(sys.argv) < 5:
                print("Usage: loki prefs add KEY VALUE", file=sys.stderr)
                sys.exit(1)
            sys.exit(prefs_add(sys.argv[3], sys.argv[4]))
        else:
            print(f"Unknown prefs subcommand: {sub}", file=sys.stderr)
            sys.exit(1)
    elif command == "start":
        sys.exit(daemon_start())
    elif command == "stop":
        sys.exit(daemon_stop())
    elif command == "status":
        sys.exit(daemon_status())
    elif command == "prompt":
        txt = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else None
        sys.exit(prompt_cmd(txt))
    else:
        print(f"Unknown command: {command}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()