# Loki

Loki is a macOS-native voice assistant that runs locally on your Mac. It listens for a wake word, processes your speech, and can also execute tasks on your computer through a command-line agent loop.

## What Loki Does

- **Voice control** — Wake up with a spoken phrase and talk to Loki.
- **Task execution** — Use `loki do "<task>"` to have Loki perform actions like running shell commands, reading files, or querying the web.
- **Kill switch** — A hotkey (`loki-kill`) lets you instantly stop any running process.
- **Notification gate** — Controls when Loki alerts you, respecting Focus mode, Do Not Disturb, and active phone calls.
- **HUD app** — A small menu-bar app (`Loki.app`) that shows approval prompts and status pulses.

## Requirements

- macOS (Apple Silicon recommended)
- Python 3.10 or later
- uv (Python package manager) — install from https://astral.sh/uv

## Quick Start

```bash
# Install Python dependencies and set up the environment
uv sync

# Run a simple task through the agent loop
uv run loki do "Summarize the files in this folder"

# Check the setup is healthy
uv run loki doctor

# Verify the macOS app is correctly built and trusted
uv run loki verify-mac

# Run the full test suite
uv run pytest

# Run the evaluation suite (15 cases)
uv run loki eval
```

## Building the macOS App

```bash
bash scripts/build_app.sh
```

This compiles the Swift HUD application and the `loki-kill` binary into `dist/Loki.app` and `bin/`.

To deploy the app to `/Applications/Loki.app`:

```bash
bash scripts/deploy_app.sh
```

## Project Layout

```
src/loki/        # Python source code
  core/          # Agent loop, guardrails, daemon, routines, HUD bus
  tools/         # Tool implementations (shell, Python, screen, web)
  voice/         # Speech-to-text and text-to-speech
  watchers/      # Notification gate and system watchers
  wake/          # Wake word detection
  memory/        # SQLite memory and FTS5 search
  evals/         # Evaluation suite definitions
scripts/         # Build, deploy, and utility scripts
swift/           # Swift sources (HUD app, kill switch, AX helper)
tests/           # pytest test suite
training/        # Kaggle training notebook for Loki-1
```

## Environment Variables

Copy `.env.example` (if present) to `.env` and set the following:

| Variable | Purpose |
|----------|---------|
| `LOKI_API_KEY` | API key for the language model provider |
| `LOKI_LOCAL_MODEL` | Path to a local model (if used) |
| `LOKI_CONFIG_PATH` | Path to the Loki config file |

## Safety Notes

- Loki blocks destructive commands (`sudo`, `rm -rf`, `dd`, `mkfs`, `killall`) unless you explicitly approve them.
- In non-interactive terminals, approvals default to **deny**.
- The `loki-kill` hotkey provides an immediate hardware-level abort of any running task.

## License

See `LICENSE` if present in the repository.