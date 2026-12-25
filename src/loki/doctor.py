from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import rich.console

console = rich.console.Console(stderr=True)


def _run(cmd: list[str]) -> str:
    """Run a command and return stdout, raising on failure."""
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Command {' '.join(cmd)} failed: {result.stderr}")
    return result.stdout.strip()


def check_macos_arm64() -> bool:
    """Verify we are on macOS arm64 (Apple Silicon)."""
    if sys.platform != "darwin":
        console.print("[red]✖️  Not macOS[/red]")
        return False
    uname = _run(["uname", "-m"])
    if "arm64" not in uname.lower():
        console.print(f"[red]✖️  Not arm64 (got {uname})[/red]")
        return False
    console.print(f"[green]✔️  macOS arm64 detected[/green]")
    return True


def check_ram() -> bool:
    """Warn if available RAM is below the 16 GB budget (informational)."""
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    gb = kb / 1_000_000
                    console.print(f"[green]✔️  RAM: {gb:.1f} GB[/green]")
                    if gb < 14:
                        console.print(
                            "[yellow]⚠️  Below recommended 16 GB – resident footprint may be tight.[/yellow]"
                        )
                    return True
    except Exception:
        pass
    return True


def check_env_permissions() -> bool:
    """Ensure ~/.loki/.env has restrictive permissions (chmod 600)."""
    env_path = Path.home() / ".loki" / ".env"
    if not env_path.exists():
        console.print("[red]✖️  ~/.loki/.env missing[/red]")
        return False
    stat = env_path.stat()
    mode = stat.st_mode & 0o777
    if mode == 0o600:
        console.print(f"[green]✔️  ~/.loki/.env permissions: {oct(mode)}[/green]")
        return True
    console.print(
        f"[yellow]⚠️  ~/.loki/.env permissions are {oct(mode)} – expected 0o600.[/yellow]"
    )
    return True


def check_api_keys() -> bool:
    """Verify that API keys are present and not the literal string 'your_key_here'."""
    from .config import config

    keys_ok = True
    for name in ("gemini_api_key", "groq_api_key", "nvidia_api_key", "openrouter_api_key"):
        val = getattr(config, name).get_secret_value()
        if not val or val.startswith("your_"):
            console.print(f"[red]✖️  {name} missing or placeholder[/red]")
            keys_ok = False
        else:
            # Mask everything after the first 4 chars
            masked = val[:4] + "•" * (len(val) - 4)
            console.print(f"[green]✔️  {name} present (masked: {masked})[/green]")
    return keys_ok


def check_persona_files() -> bool:
    """Verify that SOUL.md, PREFERENCES.md, USER.md exist."""
    base = Path.home() / ".loki"
    for fname in ("SOUL.md", "PREFERENCES.md", "USER.md"):
        p = base / fname
        if p.exists():
            console.print(f"[green]✔️  {fname} present[/green]")
        else:
            console.print(f"[yellow]⚠️  {fname} missing[/yellow]")
    return True


def doctor(verbose: bool = True) -> int:
    """Run the full doctor checklist. Returns 0 if all checks pass, 1 otherwise."""
    failures = 0
    checks = [
        ("macOS arm64", check_macos_arm64),
        ("RAM budget", check_ram),
        (".env permissions", check_env_permissions),
        ("API keys", check_api_keys),
        ("Persona files", check_persona_files),
    ]
    for label, fn in checks:
        try:
            if not fn():
                failures += 1
        except Exception as e:
            console.print(f"[red]✖️  {label} check errored: {e}[/red]")
            failures += 1

    if verbose:
        if failures:
            console.print(
                f"[red]{failures} check{'s' if failures > 1 else ''} failed[/red]"
            )
        else:
            console.print("[green]All doctor checks passed![/green]")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(doctor())