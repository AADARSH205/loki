"""Lightweight Unix socket CLIENT for HUD event pushes.

Sends single-line NDJSON events to the Loki.app server socket at HUD_SOCK.
Silently no-op if Loki.app is not running (socket not available). Never
creates or binds a socket — always a client connecting to the app's socket.
"""

from __future__ import annotations

import json
import logging
import socket
from typing import Optional
from pathlib import Path

from loki.config import HUD_SOCK

logger = logging.getLogger("loki.hud_bus_client")


class HUDBus:
    """Pure Unix socket client for sending HUD events to Loki.app.

    Does NOT bind or serve hud.sock — Loki.app owns the socket.
    All operations are non-blocking with a short timeout; they silently
    no-op if the socket is unavailable.
    """

    def __init__(self, socket_path: Path | None = None) -> None:
        self.socket_path = socket_path or HUD_SOCK

    def _connect(self, timeout: float = 0.15) -> Optional[socket.socket]:
        """Try to connect to the HUD socket; return socket or None."""
        try:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            sock.connect(str(self.socket_path))
            return sock
        except (FileNotFoundError, ConnectionRefusedError, TimeoutError, OSError):
            logger.debug(f"HUD socket not available at {self.socket_path}")
            return None

    @staticmethod
    def _safe_close(sock: Optional[socket.socket]) -> None:
        """Close a socket safely, ignoring errors."""
        try:
            sock.close()
        except Exception:
            pass

    def emit(self, payload: dict) -> bool:
        """Send a single NDJSON event to Loki.app's HUD socket.

        Serializes *payload* as ``json.dumps(payload) + "\\n"`` and sends
        it over an AF_UNIX SOCK_STREAM socket.  Returns ``True`` on success,
        ``False`` silently if the socket is unavailable or an error occurs.

        Parameters
        ----------
        payload:
            Dictionary to serialize as one NDJSON line.

        Returns
        -------
        bool
            ``True`` if the event was sent, ``False`` if silently no-op.
        """
        sock = self._connect(timeout=0.15)
        if sock is None:
            return False
        try:
            line = json.dumps(payload, separators=(",", ":")) + "\n"
            sock.sendall(line.encode("utf-8"))
            return True
        except Exception:
            logger.debug("Failed to send HUD event")
            return False
        finally:
            self._safe_close(sock)

    def emit_status(self, state: str, label: str = "") -> bool:
        """Emit a status event to Loki.app's HUD.

        Parameters
        ----------
        state:
            One of: ``idle``, ``listening``, ``thinking``, ``acting``,
            ``speaking``, ``alert``.
        label:
            Short telemetry label.

        Returns
        -------
        bool
            True if sent, False if silently no-op.
        """
        return self.emit({"type": "status", "state": state, "label": label})

    def emit_abort(self) -> bool:
        """Emit an abort event to Loki.app's HUD.

        Returns
        -------
        bool
            True if sent, False if silently no-op.
        """
        return self.emit({"type": "abort"})

    def emit_approval_request(self, req_id: str, command: str, reason: str) -> bool:
        """Emit an approval request to Loki.app's HUD.

        Sends a non-blocking approval request that Loki.app surfaces to the user.
        The user can reply via the HUD, and the daemon will receive an
        ``approval_response`` message.

        Parameters
        ----------
        req_id:
            Unique request identifier for correlating the reply.
        command:
            The command / text being approved.
        reason:
            Human-readable reason for the approval request.

        Returns
        -------
        bool
            ``True`` if the request was sent (socket available), ``False``
            silently no-op if the socket is unavailable.
        """
        payload = {
            "type": "approval_request",
            "req_id": req_id,
            "command": command,
            "reason": reason,
        }
        return self.emit(payload)

    def emit_reply(self, req_id: str, approved: bool, reply_text: str = "") -> bool:
        """Emit a reply to a prior approval request.

        Sends the user's approval decision back to Loki.app via the HUD bus.

        Parameters
        ----------
        req_id:
            The request identifier to reply to.
        approved:
            ``True`` if approved, ``False`` if denied/rejected.
        reply_text:
            Optional additional text / comment from the user.

        Returns
        -------
        bool
            ``True`` if the reply was sent, ``False`` silently no-op if the
            socket is unavailable.
        """
        payload = {
            "type": "approval_response",
            "req_id": req_id,
            "approved": approved,
            "reply_text": reply_text,
        }
        return self.emit(payload)

    def start(self) -> None:
        """No-op for compatibility; the bus starts automatically on first emit.

        Returns immediately in <1 ms — no background threads or blocking loops.
        """
        pass

    def stop(self) -> None:
        """No-op for compatibility; the bus has no background work to stop.

        Returns immediately in <1 ms.
        """
        pass


# Module-level helpers for convenience ────────────────────────────────────

_hud_bus: HUDBus | None = None


def get_hud_bus() -> HUDBus:
    """Get a ``HUDBus`` instance, creating one on first call."""
    global _hud_bus
    if _hud_bus is None:
        _hud_bus = HUDBus()
    return _hud_bus


def emit_status(state: str, label: str = "") -> bool:
    """Emit a status event via the module-level ``HUDBus``.

    Returns ``True`` if the socket was available, ``False`` silently no-op.
    """
    return get_hud_bus().emit_status(state, label)


def emit_abort() -> bool:
    """Emit an abort event via the module-level ``HUDBus``.

    Returns ``True`` if sent, ``False`` if silently no-op.
    """
    return get_hud_bus().emit_abort()


def emit_reply(req_id: str, approved: bool, reply_text: str = "") -> bool:
    """Emit a reply event via the module-level ``HUDBus``.

    Returns ``True`` if sent, ``False`` if silently no-op.
    """
    return get_hud_bus().emit_reply(req_id, approved, reply_text)


# Compatibility: keep old function-names working as aliases
emit_status.__doc__ = """Deprecated: use ``emit_status()`` or ``HUDBus.emit_status()``."""
emit_abort.__doc__ = """Deprecated: use ``emit_abort()`` or ``HUDBus.emit_abort()``."""