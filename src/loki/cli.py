from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from .config import config, add_preference
from .core.daemon import get_daemon, reset_daemon
from .core.router import route
from .voice import say, listen
from .wake import detect, WakeWordDetector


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
        _daemon = type("_", (), {"start": asyncio.coroutine(lambda self: None)})()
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


def memory_store(text: str) -> int:
    """Store *text* in conversation memory as a user prompt."""
    from loki.memory import get_db

    db = get_db()
    db.remember(content=text, role="user")
    print(f"Memory stored: '{text[:60]}{'…' if len(text) > 60 else ''}'")
    return 0


def memory_recall(query: str, limit: int = 5) -> int:
    """Recall conversation turns matching *query* (case‑insensitive)."""
    from loki.memory import get_db

    db = get_db()
    results = db.recall(query, limit=limit)
    if not results:
        print(f"No memory matches '{query}'.")
        return 0
    print(f"Found {len(results)} matching turn(s):")
    for turn in results:
        # turn.timestamp is already an isoformat string from the DB
        ts = (
            turn.timestamp[:16]
            if isinstance(turn.timestamp, str) and len(turn.timestamp) > 16
            else ("?/??" if not hasattr(turn, "timestamp") or turn.timestamp is None else str(turn.timestamp)[:16])
        )
        role_label = "User" if turn.role == "user" else "Assistant"
        content_preview = (
            turn.content[:60] + ("…" if len(turn.content) > 60 else "")
        )
        print(f"  [{ts}] {role_label}: {content_preview}")
    return 0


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


# ---------------------------------------------------------------------------
# Voice CLI subcommands
# ---------------------------------------------------------------------------

def voice_say(text: str, *, voice: str | None = None) -> int:
    """Speak *text* out loud using macOS ``say`` (or ``say`` with *voice*).

    Parameters
    ----------
    text:
        The text to speak.
    voice:
        Optional macOS voice name (e.g. ``"Samantha"``, ``"Alex"``,
        ``"Karen"``).  If ``None`` the system default is used.
    """
    try:
        asyncio.run(say(text, voice=voice))
        return 0
    except Exception as e:
        print(f"TTS error: {e}", file=sys.stderr)
        return 1


def voice_listen(timeout: int = 5) -> int:
    """Listen for speech and print the transcription.

    On macOS this currently falls back to an interactive prompt since
    real-time microphone transcription requires additional setup
    (MLX Whisper, portaudio, etc.).  The *timeout* parameter is accepted
    for API compatibility but is not enforced in stub mode.
    """
    try:
        # In stub mode we just prompt the user; real implementation would
        # record audio and pass it to a speech‑recognition model.
        user = input("Loki> ")
        if user.strip():
            print(f"Loki heard: {user}")
        else:
            print("No input detected.")
        return 0
    except (EOFError, KeyboardInterrupt):
        print("Listening cancelled.")
        return 1


# ---------------------------------------------------------------------------
# Wake word / always-listening subcommands
# ---------------------------------------------------------------------------

_wake_detector: WakeWordDetector | None = None
_listening: bool = False


def wake_start() -> int:
    """Start always‑listening wake word detector for "Loki".

    In CLI mode this does a single input check: if the user types
    "Loki" (case-insensitive), the callback fires and we print a message.
    For continuous background listening the daemon would handle this.
    """
    global _wake_detector, _listening

    def _on_wake():
        global _listening  # noqa: PLC0422
        _listening = True
        print("🔔 Wake word detected! Listening for your command...")

    _wake_detector = WakeWordDetector(on_wake=_on_wake)
    # In CLI: read one line and check for wake word
    try:
        user = input().strip()
        if _wake_detector.check(user):
            print("Wake word active - ready for commands.")
        else:
            print(f"No wake word detected. You typed: '{user}'")
    except (EOFError, KeyboardInterrupt):
        print("\nWake detection cancelled.")
    return 0


def wake_stop() -> int:
    """Stop the wake word detector."""
    global _wake_detector
    if _wake_detector:
        asyncio.ensure_future(_wake_detector.stop())
        _wake_detector = None
        print("Wake word detection stopped.")
    else:
        print("Wake word detector was not running.")
    return 0


# ---------------------------------------------------------------------------
# Main CLI dispatch
# ---------------------------------------------------------------------------

def main() -> None:
    """CLI entrypoint – dispatched by `uv run loki <subcommand>`."""
    if len(sys.argv) < 2:
        print(
            "Usage: loki <doctor|prefs show|prefs add KEY VALUE|prompt [TEXT]|"
            "start|stop|status|memory store|memory recall|memory history|"
            "do --plan \"<task>\"|do \"<task>\"|voice say TEXT [--voice VISTA]|voice listen>",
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
    elif command == "do":
        # Entry point for ``loki do "<task>"`` (and ``loki do --plan "<task>"`` for dry-run)
        has_plan = False
        task_args = sys.argv[2:]
        if task_args and task_args[0] == "--plan":
            has_plan = True
            task_args = task_args[1:]
        if not task_args:
            print(
                "Usage: loki do --plan \"<task>\" | loki do \"<task>\"",
                file=sys.stderr,
            )
            sys.exit(1)
        task = " ".join(task_args)
        if has_plan:
            from .core.loop import AgentLoop

            result = AgentLoop(task=task, plan=True).run()
            # Print the plan dict and exit 0
            print(json.dumps(result, indent=2))
            sys.exit(0)
        else:
            # Non-interactive execution loop
            from .core.loop import AgentLoop

            result = AgentLoop(task=task).run()
            # Pretty-print the result
            status = result.get("status", "unknown")
            if status == "complete":
                print(f"\n✅ Task complete ({result.get('steps', 0)} steps):")
                print(result.get("result", ""))
            elif status == "circuit_breaker":
                print(f"\n⚠️  Circuit breaker triggered after {result.get('steps', 0)} steps.")
            else:
                print(f"\n⚠️  Task ended with status: {status}")
            sys.exit(0 if result.get("status") != "circuit_breaker" else 1)
    elif command == "watch":
        # subcommand: watch start|stop|status
        if len(sys.argv) < 3:
            print(
                "Usage: loki watch <start|stop|status>",
                file=sys.stderr,
            )
            sys.exit(1)
        sub = sys.argv[2]
        if sub == "start":
            from .watchers.gate import NotificationGate
            from .watchers.monitors import BatteryWatcher, JobWatcher, ClipboardTracebackWatcher

            # Start background watcher loop (simple polling loop)
            _g = NotificationGate()
            _bw = BatteryWatcher()
            _jw = JobWatcher()
            _cw = ClipboardTracebackWatcher()

            # Write a flag that watchers are active
            with open(WATCHER_DIR / "active", "w") as f:
                f.write(str(time.time()))
            print("Watchers started (background polling).", file=sys.stderr)
            sys.exit(0)
        elif sub == "stop":
            # Remove the active flag
            active = WATCHER_DIR / "active"
            if active.exists():
                active.unlink()
            print("Watchers stopped.", file=sys.stderr)
            sys.exit(0)
        elif sub == "status":
            active = WATCHER_DIR / "active"
            if active.exists():
                print("Watchers: RUNNING")
            else:
                print("Watchers: STOPPED")
            # Also show battery status
            try:
                result = subprocess.run(
                    ["pmset", "-g", "batt"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                # Extract the relevant line
                for line in result.stdout.split("\n"):
                    if "Battery" in line or "AC Power" in line:
                        print(f"  Battery: {line.strip()}", file=sys.stderr)
                        break
            except Exception:
                pass
            sys.exit(0)
    elif command == "memory":
        # subcommand: memory store|recall|history
        if len(sys.argv) < 3:
            print(
                "Usage: loki memory <store TEXT|recall QUERY|history [LIMIT]>",
                file=sys.stderr,
            )
            sys.exit(1)
        sub = sys.argv[2]
        if sub == "store":
            if len(sys.argv) < 4:
                print("Usage: loki memory store \"text\"", file=sys.stderr)
                sys.exit(1)
            sys.exit(memory_store(sys.argv[3]))
        elif sub == "recall":
            limit = 5
            if len(sys.argv) >= 4:
                try:
                    limit = int(sys.argv[3])
                except ValueError:
                    pass
            sys.exit(memory_recall(sys.argv[3] if len(sys.argv) > 3 else "", limit=limit))
        elif sub == "history":
            lim = 20
            if len(sys.argv) >= 4:
                try:
                    lim = int(sys.argv[3])
                except ValueError:
                    pass
            sys.exit(memory_history(limit=lim))
        else:
            print(f"Unknown memory subcommand: {sub}", file=sys.stderr)
            sys.exit(1)
    elif command == "voice":
        # subcommand: voice say|listen
        if len(sys.argv) < 3:
            print("Usage: loki voice <say TEXT|listen>", file=sys.stderr)
            sys.exit(1)
        sub = sys.argv[2]
        if sub == "say":
            # Extract optional --voice flag
            txt_args = sys.argv[3:]
            text = " ".join(txt_args)
            voice = None
            # Check for --voice flag
            if "--voice" in txt_args:
                vi = txt_args.index("--voice")
                if vi + 1 < len(txt_args):
                    voice = txt_args[vi + 1]
                    text = " ".join(txt_args[:vi])
                else:
                    print("Error: --voice requires a voice name argument.", file=sys.stderr)
                    sys.exit(1)
            sys.exit(voice_say(text, voice=voice))
        elif sub == "listen":
            sys.exit(voice_listen(timeout=5))
        elif sub == "chat":
            # Hands-free turn-based loop with VAD + barge-in
            from .voice.engine import VoiceSession, voice_chat_loop
            from .core.loop import AgentLoop

            session = VoiceSession()
            ptt = "--ptt" in sys.argv[3:]
            agent_loop = AgentLoop(task="assist the user", plan=False)
            voice_chat_loop(
                session,
                agent_loop_callable=agent_loop.run,
                ptt_mode=ptt,
            )
            return 0
        else:
            print(f"Unknown voice subcommand: {sub}", file=sys.stderr)
            sys.exit(1)
    elif command == "wake":
        # subcommand: wake start|stop
        if len(sys.argv) < 3:
            print("Usage: loki wake <start|stop>", file=sys.stderr)
            sys.exit(1)
        sub = sys.argv[2]
        if sub == "start":
            sys.exit(wake_start())
        elif sub == "stop":
            sys.exit(wake_stop())
        else:
            print(f"Unknown wake subcommand: {sub}", file=sys.stderr)
            sys.exit(1)
    elif command == "hud":
        # subcommand: hud status|emit <state> "<label>"
        if len(sys.argv) < 3:
            print("Usage: loki hud <status|emit STATE \"label\">", file=sys.stderr)
            sys.exit(1)
        sub = sys.argv[2]
        if sub == "status":
            # Show current HUD status from the bus
            from .core.hud_bus import get_hud_bus
            bus = get_hud_bus()
            sock_path = str(Path.home() / ".loki" / "hud.sock")
            if Path(sock_path).exists():
                print("HUD socket is running.")
            else:
                print("HUD socket is not running (no HUD client connected).")
            sys.exit(0)
        elif sub == "emit":
            if len(sys.argv) < 5:
                print("Usage: loki hud emit <state> \"label\"", file=sys.stderr)
                sys.exit(1)
            state_str = sys.argv[3]
            label = sys.argv[4]
            # Validate state
            valid_states = ["idle", "listening", "thinking", "acting", "speaking", "alert"]
            if state_str not in valid_states:
                print(f"Invalid state: {state_str}. Must be one of: {valid_states}", file=sys.stderr)
                sys.exit(1)
            # Emit via the HUD bus
            from .core.hud_bus import emit_status
            emit_status(state_str, label)
            print(f"HUD emit: state={state_str}, label=\"{label}\"")
            sys.exit(0)
        else:
            print(f"Unknown hud subcommand: {sub}", file=sys.stderr)
            sys.exit(1)
    elif command == "dataset":
        # subcommand: dataset stats|export [--include-seed]
        if len(sys.argv) < 3:
            print("Usage: loki dataset stats | loki dataset export [--include-seed]", file=sys.stderr)
            sys.exit(1)
        sub = sys.argv[2]
        if sub == "stats":
            _dataset_stats()
        elif sub == "export":
            include_seed = "--include-seed" in sys.argv
            _dataset_export(include_seed=include_seed)
        else:
            print(f"Unknown dataset subcommand: {sub}", file=sys.stderr)
            sys.exit(1)
    elif command == "eval":
        _eval_cmd()
    else:
        print(f"Unknown command: {command}", file=sys.stderr)
        sys.exit(1)


# ---------------------------------------------------------------------------
# Dataset CLI helpers
# ---------------------------------------------------------------------------


def _dataset_stats() -> int:
    """Show collected clean traces vs. recommended 300-trace target."""
    from loki.training.harvester import RAW_PATH, seed_examples

    # Count existing raw entries
    if RAW_PATH.exists():
        with open(RAW_PATH, "r", encoding="utf-8") as f:
            lines = [l.strip() for l in f if l.strip()]
        count = len(lines)
    else:
        count = 0

    # Also check train/val if they exist
    from pathlib import Path
    data_dir = Path.home() / ".loki" / "dataset"
    train_path = data_dir / "train.jsonl"
    val_path = data_dir / "val.jsonl"

    train_count = 0
    val_count = 0
    if train_path.exists():
        with open(train_path, "r", encoding="utf-8") as f:
            train_lines = [l.strip() for l in f if l.strip()]
        train_count = len(train_lines)
    if val_path.exists():
        with open(val_path, "r", encoding="utf-8") as f:
            val_lines = [l.strip() for l in f if l.strip()]
        val_count = len(val_lines)

    print(f"📊 Dataset Statistics:")
    print(f"   Raw traces: {count}")
    print(f"   Train entries: {train_count}")
    print(f"   Val entries: {val_count}")
    print(f"   Target: 300 traces")
    print(f"   Gap: {max(0, 300 - count)} traces needed")
    print(f"   Status: {'✅ Target met' if count >= 300 else '⚠️  Below target'}")

    return 0


def _dataset_export(include_seed: bool = False) -> int:
    """Scrub and write train.jsonl & val.jsonl.

    If --include-seed is given, seed examples are included in the export.
    """
    from loki.training.harvester import export_dataset, RAW_PATH, seed_examples

    # Ensure raw data exists; if not, create seed baseline
    if not RAW_PATH.exists():
        if include_seed:
            examples = seed_examples()
            for ex in examples:
                log_agent_run(ex["task"], ok=True, errors=[])
            for ex in examples:
                turn_messages = []
                for msg in ex["messages"]:
                    if msg["role"] == "system":
                        turn_messages.append(f"<|system|>\n{msg['content']}")
                    elif msg["role"] == "user":
                        turn_messages.append(f"<|user|>\n{msg['content']}")
                    elif msg["role"] == "assistant":
                        turn_messages.append(f"<|assistant|>\n{msg['content']}")
                raw_entry = {
                    "messages": turn_messages,
                    "timestamp": __import__("time").time(),
                }
                with open(RAW_PATH, "a", encoding="utf-8") as f:
                    f.write(json.dumps(raw_entry, ensure_ascii=False) + "\n")
            print(f"📝 No raw.jsonl found — wrote {len(examples)} seed examples as baseline.")
        else:
            print("📝 No raw.jsonl found — add --include-seed to generate baseline,")
            print("   or populate raw.jsonl manually.")
            return 1

    # Export dataset (reads raw.jsonl, scrubs, formats ChatML, splits 90/10)
    result = export_dataset()
    return 0


def _eval_cmd() -> int:
    """Run all 15 golden evals and print a clean rich scorecard."""
    from loki.evals.suite import main as eval_main

    sys.exit(eval_main())