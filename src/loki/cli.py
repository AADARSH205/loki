from __future__ import annotations

import sys
from typing import Optional

from .config import config, add_preference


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


def prompt_cmd(text: Optional[str] = None) -> int:
    """Simple chat prompt using the configured LLM lane (stub)."""
    from .router import route  # lazy import to avoid circular deps at module load

    user = text or input("Loki> ")
    if not user.strip():
        print("Please say something.", file=sys.stderr)
        return 1
    # Minimal routing – just echo for now; real router in Phase 2.
    print(f"Loki heard: {user}")
    return 0


def main() -> None:
    """CLI entrypoint – dispatched by `uv run loki <subcommand>`."""
    if len(sys.argv) < 2:
        print(
            "Usage: loki <doctor|prefs show|prefs add KEY VALUE|prompt [TEXT]>",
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
    elif command == "prompt":
        txt = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else None
        sys.exit(prompt_cmd(txt))
    else:
        print(f"Unknown command: {command}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()