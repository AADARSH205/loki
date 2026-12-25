from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from loki.config import config

logger = logging.getLogger("loki.daemon")


# ---------------------------------------------------------------------------
# NDJSON protocol constants
# ---------------------------------------------------------------------------

class ServerState:
    IDLE = "Idle"
    LISTENING = "Listening"
    THINKING = "Thinking"
    ACTING = "Acting"
    SPEAKING = "Speaking"


# ---------------------------------------------------------------------------
# Unix‑socket daemon
# ---------------------------------------------------------------------------


class Daemon:
    """Persistent asyncio Unix‑socket server.

    Listens on ``~/.loki/loki.sock`` and speaks NDJSON:

    * Client → Daemon: ``{"type": "input", "text": "...", "context": {...}}``
    * Client → Daemon: ``{"type": "abort"}``
    * Daemon → Client: ``{"type": "status", "state": "...", "label": "..."}``
    * Daemon → Client: ``{"type": "speak", "chunk": "..."}``
    """

    def __init__(self, socket_path: Path | None = None) -> None:
        self.socket_path = socket_path or Path.home() / ".loki" / "loki.sock"
        self._server: asyncio.Server | None = None
        self._client_connected: asyncio.Future | None = None
        self._state = ServerState.IDLE
        self._abort_event = asyncio.Event()
        self._task: asyncio.Task | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Start the unix‑socket server, removing any old socket file."""
        if self.socket_path.exists():
            self.socket_path.unlink()
        self._server = await asyncio.start_unix_server(
            self._handle_client, str(self.socket_path)
        )
        logger.info("Loki daemon listening on %s", self.socket_path)
        # Ensure permissions are restrictive
        self.socket_path.chmod(0o700)

    async def stop(self) -> None:
        """Gracefully stop the daemon."""
        if self._server:
            self._server.close()
            await self._server.wait_closed()
        self.socket_path.unlink(missing_ok=True)
        logger.info("Loki daemon stopped")

    async def run_forever(self) -> None:
        """Keep the daemon alive (called after ``start``)."""
        # The server runs in the background; we just await cancellation.
        try:
            await asyncio.Future()  # run forever
        except asyncio.CancelledError:
            pass

    # ------------------------------------------------------------------
    # Client handling
    # ------------------------------------------------------------------

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Handle a single client connection."""
        logger.debug("Client connected from %s", writer.get_extra_info("peername"))
        try:
            while True:
                raw = await reader.readline()
                if not raw:
                    break
                raw_str = raw.decode().strip()
                try:
                    msg = json.loads(raw_str)
                except json.JSONDecodeError:
                    # Send error and continue
                    logger.warning("Malformed JSON from client: %s", raw_str)
                    writer.write(
                        json.dumps({"type": "status", "state": "error", "label": "malformed"}).encode() + b"\n"
                    )
                    await writer.drain()
                    continue

                # Dispatch by type
                msg_type = msg.get("type")
                if msg_type == "input":
                    text = msg.get("text", "")
                    context = msg.get("context", {})
                    await self._process_input(text, context, writer)
                elif msg_type == "abort":
                    logger.info("Abort requested by client")
                    self._abort_event.set()
                    writer.write(json.dumps({"type": "status", "state": "aborted", "label": "..."}).encode() + b"\n")
                    await writer.drain()
                    # After abort, we could close connection or continue
                    # For simplicity, stop handling further messages
                    break
                elif msg_type == "status":
                    # Echo back current state? Optional.
                    pass
                else:
                    logger.warning("Unknown message type: %s", msg_type)
                    writer.write(json.dumps({"type": "status", "state": "error", "label": "unknown type"}).encode() + b"\n")
                    await writer.drain()
        except Exception as e:
            logger.exception("Error handling client: %s", e)
        finally:
            writer.close()
            await writer.wait_closed()
            logger.debug("Client disconnected")

    # ------------------------------------------------------------------
    # Input processing – simple echo‑based implementation for Phase 3
    # ------------------------------------------------------------------

    async def _process_input(self, text: str, context: dict, writer: asyncio.StreamWriter) -> None:
        """Process an input text and send status/speak messages."""

        # Set state to LISTENING then THINKING
        self._state = ServerState.LISTENING
        await self._broadcast_status(writer)

        # Simulate some work (e.g., routing, tool use)
        # For now, just echo a short response after a tiny delay
        await asyncio.sleep(0.05)  # minimal lag

        # Send a status update
        self._state = ServerState.THINKING
        await self._broadcast_status(writer)

        # Send a "speak" chunk (mirror the input truncated)
        chunk = text[:40] + ("…" if len(text) > 40 else "")
        self._state = ServerState.SPEAKING
        await self._broadcast_speak(writer, chunk)

        # Reset to IDLE
        self._state = ServerState.IDLE
        await self._broadcast_status(writer)

    # ------------------------------------------------------------------
    # Helper: broadcast NDJSON messages
    # ------------------------------------------------------------------

    async def _broadcast_status(self, writer: asyncio.StreamWriter) -> None:
        payload = json.dumps({"type": "status", "state": self._state, "label": self._state})
        writer.write((payload + "\n").encode())
        await writer.drain()

    async def _broadcast_speak(self, writer: asyncio.StreamWriter, chunk: str) -> None:
        payload = json.dumps({"type": "speak", "chunk": chunk})
        writer.write((payload + "\n").encode())
        await writer.drain()


# ---------------------------------------------------------------------------
# Module‑level convenience
# ---------------------------------------------------------------------------

_daemon: Daemon | None = None


async def get_daemon() -> Daemon:
    """Return the global daemon instance, starting it if needed."""
    global _daemon
    if _daemon is None:
        _daemon = Daemon()
        await _daemon.start()
    return _daemon


def reset_daemon() -> None:
    """Clear the global daemon (useful for tests)."""
    global _daemon
    _daemon = None