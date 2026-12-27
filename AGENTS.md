# Loki — Agent Context for AI Assistants

This document describes the Loki repository so that AI assistants and human developers can quickly understand its structure, behavior, and constraints.

## Project Overview

Loki is a macOS-native voice assistant with a command-line agent loop. It runs locally on your Mac and can execute tasks through shell, Python, screen, and web tools. There is also a pure-Swift HUD app (`Loki.app`) that provides approvals, status pulses, and a hardware kill switch.

## Key Modules

| Path | Purpose |
|------|---------|
| `src/loki/cli.py` | Main CLI entry point (`loki <command>`) |
| `src/loki/core/loop.py` | Agent loop with tool dispatch and circuit breakers |
| `src/loki/core/guardrails.py` | Command blocking, output capping, approval timeouts |
| `src/loki/core/daemon.py` | Long-running daemon that hosts worker processes |
| `src/loki/core/hud_bus.py` | Unix socket bus between Python backend and HUD app |
| `src/loki/core/router.py` | Routes tasks to tools |
| `src/loki/core/routines.py` | Scheduled routine storage and parsing |
| `src/loki/tools/` | Tool implementations (os_shell, web, screen, builder) |
| `src/loki/watchers/` | Notification gate and system watchers |
| `src/loki/voice/` | Speech-to-text / text-to-speech engine |
| `src/loki/memory/` | SQLite memory store and FTS5 search |
| `src/loki/wake/` | Wake word detection |
| `swift/LokiApp/main.swift` | Pure-Swift HUD app source |
| `swift/loki_kill.swift` | Kill switch CLI binary source |
| `swift/loki_ax.swift` | Accessibility helper CLI source |
| `scripts/build_app.sh` | Builds `bin/` binaries and `dist/Loki.app` |
| `scripts/deploy_app.sh` | Deploys app to `/Applications` and verifies codesign |
| `scripts/setup_dev_cert.sh` | Sets up a dev code-signing identity |
| `scripts/import_loki1.sh` | Imports a Kaggle-trained Loki-1 model into `~/.loki/models` |

## Build & Test Commands

```bash
bash scripts/build_app.sh           # Compile Swift binaries and app bundle
bash scripts/deploy_app.sh          # Deploy to /Applications and verify codesign
uv run pytest                       # Full test suite (161 tests)
uv run loki eval                    # Evaluation suite (15/15 cases)
uv run loki verify-mac              # macOS verification (5/5 checks)
```

## Architecture Notes

- The Python backend is a package under `src/loki/` with a console script entry point `loki = loki.cli:main`.
- The HUD app is a pure-Swift `NSApplication` with `LSUIElement=true` (menu-bar only). It communicates with Python over a Unix socket (`~/.loki/hud.sock`).
- The kill switch (`loki-kill`) is a compiled Swift binary. On `--check` it reports whether Accessibility and Input Monitoring are trusted. On `--daemon` it sends an abort message to the daemon socket.
- `build_app.sh` compiles `swift/loki_ax.swift`, `swift/loki_kill.swift`, and `swift/LokiApp/main.swift`. All three must exist for a clean build; `build_app.sh` skips missing sources with a warning.
- `.gitignore` ignores `__pycache__/`, `*.env`, and `dist/` but **not** `bin/` — compiled binaries in `bin/` are tracked in git.

## Constraints and Safety

- Never delete `.env` or any secrets. Never force-push, reset, or discard user changes. Do not change repo visibility.
- Preserve existing architecture, features, dependencies, environment variables, entry points, and APIs/routes. No breaking changes.
- Prioritize stability over aggressive cleanup. Only delete files whose removal is proven safe.
- If a file's purpose is unclear, keep it and report it.
- Verify by actually running commands. Do not claim a test/build pass without executing it. Report limitations (e.g., missing credentials or external services) rather than pretending success.

## Known Quirks

- `scripts/import_loki1.sh` writes to `~/.loki/.env` and `chmod 600` it; it expects the input to be a directory or `.zip` of merged weights.
- `swift/loki_kill.swift` performs a simple Accessibility trust check. Input Monitoring is not separately verified.
- `bin/loki-kill` is tracked in git; rebuild it after modifying `swift/loki_kill.swift`.
- `tests/test_phase11_live.py` includes live tests that launch `scripts/deploy_app.sh` and `loki verify-mac`.