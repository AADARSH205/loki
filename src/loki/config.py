from __future__ import annotations

import os
from pathlib import Path
from pydantic import BaseModel, Field, SecretStr


# ── Two Unix socket paths (ONE source of truth) ───────────────────────────────
# Never hardcode these paths in source code; import from here instead.
DAEMON_SOCK: Path = Path.home() / ".loki" / "loki.sock"
HUD_SOCK: Path = Path.home() / ".loki" / "hud.sock"


class LokiConfig(BaseModel):
    """Pydantic settings for Loki.

    All values are read from the environment (``~/.loki/.env``) and
    never printed to logs or stdout.
    """

    gemini_api_key: SecretStr = Field(
        default=..., description="Gemini API key (Flash / Flash‑Lite)"
    )
    groq_api_key: SecretStr = Field(
        default=..., description="Groq API key (fast reflex lane)"
    )
    nvidia_api_key: SecretStr = Field(
        default=..., description="NVIDIA NIM / API key"
    )
    openrouter_api_key: SecretStr = Field(
        default=..., description="OpenRouter API key (:free lane)"
    )
    local_model: str = Field(
        default="mlx-community/Qwen3-4B-4bit",
        description="Local 4‑bit MLX model name",
    )

    # Derived paths
    data_dir: Path = Field(default_factory=lambda: Path.home() / ".loki")
    learning_dir: Path = Field(
        default_factory=lambda: Path.home() / "loki_learning"
    )
    env_path: Path = Field(
        default_factory=lambda: Path.home() / ".loki" / ".env"
    )

    @classmethod
    def load(cls) -> "LokiConfig":
        """Load config from environment variables.

        The environment file ``~/.loki/.env`` should contain lines like::

            GEMINI_API_KEY=xxxx
            GROQ_API_KEY=xxxx
            NVIDIA_API_KEY=xxxx
            OPENROUTER_API_KEY=xxxx
            LOKI_LOCAL_MODEL=mlx-community/Qwen3-4B-4bit
        """
        env_path = cls.model_fields["env_path"].default_factory()
        if env_path.exists():
            # Simple key=value parsing (no extra deps)
            local_env = {}
            with open(env_path) as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        k, v = line.split("=", 1)
                        local_env[k.strip()] = v.strip()
            # Override with OS env if present
            local_env.update(os.environ)
        else:
            local_env = os.environ

        return cls(
            gemini_api_key=SecretStr(local_env.get("GEMINI_API_KEY", "")),
            groq_api_key=SecretStr(local_env.get("GROQ_API_KEY", "")),
            nvidia_api_key=SecretStr(local_env.get("NVIDIA_API_KEY", "")),
            openrouter_api_key=SecretStr(local_env.get("OPENROUTER_API_KEY", "")),
            local_model=local_env.get("LOKI_LOCAL_MODEL", "mlx-community/Qwen3-4B-4bit"),
        )

    def build_system_prompt(self, user_text: str) -> str:
        """Return a concise system prompt that enforces the ``Like Me`` persona.

        The prompt is kept under 3 lines when rendered to the user.
        """
        return (
            "You are Loki, a straight‑to‑the‑point macOS voice assistant. "
            "Reply in 1–3 lines max, zero fluff, zero lectures. "
            f"User said: {user_text}"
        )


# Global convenience – load once at import time
config = LokiConfig.load()


def add_preference(key: str, value: str) -> None:
    """Store a user preference correction.

    The entry is appended (or overwritten) in ``~/.loki/PREFERENCES.md``
    and also written as a timestamped rule in ``~/loki_learning/`` so
    that future sessions pick it up automatically.
    """
    pref_file = Path.home() / ".loki" / "PREFERENCES.md"
    line = f"- **{key}**: {value}\n"
    # Read existing, avoid duplicates
    existing = ""
    if pref_file.exists():
        existing = pref_file.read_text()
    # Simple overwrite: append if not present
    if key not in existing:
        with open(pref_file, "a") as f:
            f.write(line)

    # Also write a timestamped rule in the learning dir
    rule_file = Path.home() / "loki_learning" / f"pref_{key.replace(' ', '_')}_{__import__('datetime').datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    rule_file.write_text(f"{key}: {value}\n")