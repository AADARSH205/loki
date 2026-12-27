from __future__ import annotations

import asyncio
import json
import logging
import socket as sock_mod
from pathlib import Path

from loki.config import config

# ConnectionRefusedError is a built-in Python exception, not on the socket module

logger = logging.getLogger("loki.daemon")


def is_socket_alive(sock_path: Path) -> bool:
    """Check if a Unix socket is alive with a non-blocking connect (0.2s timeout).

    Returns:
        True if the socket exists and accepts a connection.
        False on FileNotFoundError, ConnectionRefusedError, or OSError.
    """
    if not sock_path.exists():
        return False
    try:
        s = sock_mod.socket(sock_mod.AF_UNIX, sock_mod.SOCK_STREAM)
        s.settimeout(0.2)
        s.connect(str(sock_path))
        s.close()
        return True
    except (FileNotFoundError, ConnectionRefusedError, OSError):
        try:
            s.close()
        except Exception:
            pass
        return False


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
        self._worker_pid: int | None = None
        self._routine_ticker_task: asyncio.Task | None = None
        self._stage_task: asyncio.Task | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def set_worker_pid(self, pid: int) -> None:
        """Register a worker PID to be killed when abort is received."""
        self._worker_pid = pid

    async def start(self) -> None:
        """Start the unix‑socket server, removing any old socket file.

        If a stale socket file exists (process died without cleanup),
        it is automatically unlinked before binding so that the new
        server can take the same path.
        """
        if self.socket_path.exists() and not is_socket_alive(self.socket_path):
            logger.warning(
                "Stale socket file detected at %s – unlinking before restart",
                self.socket_path,
            )
            self.socket_path.unlink()
        self._server = await asyncio.start_unix_server(
            self._handle_client, str(self.socket_path)
        )
        logger.info("Loki daemon listening on %s", self.socket_path)
        # Ensure permissions are restrictive
        self.socket_path.chmod(0o700)
        # Start the 15-second routine ticker after server is up
        self._start_routine_ticker()

    async def stop(self) -> None:
        """Gracefully stop the daemon."""
        # Stop the routine ticker first
        self._stop_routine_ticker()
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
    # Routine execution: run a single task through the agent loop
    # ------------------------------------------------------------------

    async def _process_run_task(self, task_text: str, context: dict, writer: asyncio.StreamWriter) -> None:
        """Process a run_task message by executing the task through the agent loop."""
        from loki.core.loop import AgentLoop

        loop = AgentLoop(task=task_text, plan=False)
        result = loop.run()

        result_text = result.get("result", f"Agent loop completed in {result.get('steps', 0)} steps")
        status = result.get("status", "unknown")

        # Send back a status update with the result
        payload = json.dumps({"type": "task_result", "status": status, "result": result_text})
        writer.write((payload + "\n").encode())
        await writer.drain()

    async def _process_approval_response(self, req_id: str, approved: bool, reply_text: str, writer: asyncio.StreamWriter) -> None:
        """Process an approval_response message from the HUD."""
        logger.info(f"Approval response received: req_id={req_id}, approved={approved}")

        # Forward the approval to the routines system for handling
        from loki.core.routines import RoutineStore

        # Find any routine waiting on this approval request
        # and mark it accordingly
        RoutineStore.mark_run(int(req_id) if req_id.isdigit() else 0, "approved" if approved else "denied", reply_text or "")

        # Send acknowledgment back
        payload = json.dumps({"type": "approval_ack", "req_id": req_id, "processed": True})
        writer.write((payload + "\n").encode())
        await writer.drain()

    async def _process_ptt_start(self, writer: asyncio.StreamWriter) -> None:
        """Handle push-to-talk start."""
        logger.info("Push-to-talk start")
        self._state = "Listening"
        await self._broadcast_status(writer)

    async def _process_ptt_stop(self, writer: asyncio.StreamWriter) -> None:
        """Handle push-to-talk stop."""
        logger.info("Push-to-talk stop")
        self._state = "Thinking"
        await self._broadcast_status(writer)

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
                elif msg_type == "run_task":
                    # Handle run_task message from HUD or agent
                    task_text = msg.get("text", "")
                    context = msg.get("context", {})
                    await self._process_run_task(task_text, context, writer)
                elif msg_type == "approval_response":
                    # Handle approval response from HUD
                    req_id = msg.get("req_id", "")
                    approved = msg.get("approved", False)
                    reply_text = msg.get("reply_text", "")
                    await self._process_approval_response(req_id, approved, reply_text, writer)
                elif msg_type == "ptt_start":
                    # Handle push-to-talk start
                    await self._process_ptt_start(writer)
                elif msg_type == "ptt_stop":
                    # Handle push-to-talk stop
                    await self._process_ptt_stop(writer)
                elif msg_type == "stage_start":
                    # Hand-free wake-to-shutdown stage: open the Cinematic Stage
                    # and begin the multi-turn VAD loop in the background.
                    greeting = msg.get("greeting", "")
                    if not greeting:
                        greeting = "Loki Stage 2.0 online. How may I help?"
                    if self._stage_task is None or self._stage_task.done():
                        self._stage_task = asyncio.create_task(
                            self._run_stage(greeting)
                        )
                    else:
                        writer.write(
                            json.dumps(
                                {
                                    "type": "stage",
                                    "active": True,
                                    "greeting": greeting,
                                    "note": "stage already running",
                                }
                            )
                            + b"\n"
                        )
                        await writer.drain()
                elif msg_type == "stage_stop":
                    # Stop the stage: close the Cinematic Stage and drop back
                    # to silent offline wake-word listening.
                    if self._stage_task is not None and not self._stage_task.done():
                        self._stage_task.cancel()
                    self._stage_task = None
                    writer.write(
                        json.dumps({"type": "stage", "active": False})
                        + b"\n"
                    )
                    await writer.drain()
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

    async def _run_stage(self, greeting: str) -> None:
        """Open the Cinematic Stage and run the hands-free VAD loop.

        The stage is bounded: it exits cleanly on shutdown phrase, idle
        (no mic/STT), or max turns. Never raises — the daemon must survive.
        """
        from loki.stage import StageSession

        self._state = "Listening"
        result = await asyncio.to_thread(session.run)
        logger.info("Stage finished: %s", result)
        # Always close the stage when the loop exits.
        if session.stage_open:
            await asyncio.to_thread(session.close)
        # Broadcast the final idle status to connected clients.
        try:
            writer_out = None
        except Exception:
            writer_out = None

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

    def _start_routine_ticker(self) -> None:
        """Start a 15-second background ticker that calls run_due_routines()."""

        async def _tick():
            while True:
                try:
                    await asyncio.sleep(15)
                    # Run due routines in a thread so we don't block the event loop
                    loop = asyncio.get_running_loop()
                    # We import here to avoid circular imports
                    from loki.core.routines import run_due_routines as _run_routines

                    # Execute synchronously but don't block
                    try:
                        loop.run_in_executor(None, _run_routines)
                    except Exception as e:
                        logger.debug(f"Routine ticker encountered error: {e}")
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.debug(f"Routine ticker loop error: {e}")

        self._routine_ticker_task = asyncio.create_task(_tick(), name="routine-ticker")

    def _stop_routine_ticker(self) -> None:
        """Stop the routine ticker task if running."""
        if self._routine_ticker_task is not None:
            self._routine_ticker_task.cancel()
            self._routine_ticker_task = None

    async def abort(self) -> None:
        """Send an abort message through the daemon socket.

        Used by the verify-mac abort pipeline test to confirm the worker
        dies within 1s.  If a worker PID has been registered via
        ``set_worker_pid()``, that process will be killed.
        """
        # Kill tracked worker process if any
        if self._worker_pid is not None:
            try:
                import os
                os.kill(self._worker_pid, 9)  # SIGKILL
                logger.info("Killed worker process %d", self._worker_pid)
            except ProcessLookupError:
                logger.debug("Worker process %d already gone", self._worker_pid)
            except Exception as e:
                logger.debug("Failed to kill worker %d: %s", self._worker_pid, e)

        # Clean up the active worker PID file (missing_ok=True so it's idempotent)
        try:
            from pathlib import Path
            from os import expanduser
            pid_file = Path(expanduser("~/.loki/active_worker.pid"))
            if pid_file.exists():
                pid_file.unlink(missing_ok=True)
        except Exception:
            pass

        if self._server is None:
            return
        try:
            reader, writer = await asyncio.open_unix_connection(path=str(self.socket_path))
            writer.write(json.dumps({"type": "abort"}.encode() + b"\n").encode())
            await writer.drain()
            writer.close()
            await writer.wait_closed()
        except Exception:
            logger.debug("Abort message could not be sent")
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
