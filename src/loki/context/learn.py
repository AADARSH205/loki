from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Dict, Any, List, Optional

import logging
logger = logging.getLogger("loki.context.learn")


def _preferences_path() -> Path:
    """Return path to persistent preferences file."""
    return Path.home() / ".loki" / "preferences.json"


def _load_preferences() -> Dict[str, Any]:
    """Load preferences from persistent JSON file."""
    p = _preferences_path()
    if p.exists():
        try:
            return json.loads(p.read_text())
        except (json.JSONDecodeError, OSError) as e:
            logger.warning(f"Could not load preferences: {e}")
    return {}


def _save_preferences(prefs: Dict[str, Any]) -> None:
    """Save preferences to persistent JSON file."""
    p = _preferences_path()
    try:
        p.write_text(json.dumps(prefs, indent=2))
    except OSError as e:
        logger.warning(f"Could not save preferences: {e}")


def learn_preferences_from_feedback(turn_id: int, feedback: str) -> Dict[str, Any]:
    """Extract learning rules from user feedback and update preferences.

    This is called when user gives feedback on a conversation turn.
    It extracts patterns and updates the preference store.

    Parameters
    ----------
    turn_id : int
        The DB ID of the conversation turn being corrected.
    feedback : str
        The user's correction/feedback text.

    Returns
    -------
    Dict[str, Any]
        Updated preferences dictionary.
    """
    # In a more sophisticated system, we'd use NLP to extract patterns.
    # For now, we use simple keyword-based learning.

    prefs = _load_preferences()

    # Normalize feedback to lowercase for matching
    fb_lower = feedback.lower().strip()

    # Simple preference extraction rules:
    # - If feedback mentions "don't do X" or "avoid X", add to avoid list
    # - If feedback mentions "always do X" or "prefer X", add to prefer list
    # - If feedback mentions specific topics, tag them

    if "never" in fb_lower or "avoid" in fb_lower:
        # Extract what to avoid (simple: look for words after "avoid" / "never")
        words = fb_lower.split()
        for i, w in enumerate(words):
            if w in ("avoid", "never", "stop", "don't") and i + 1 < len(words):
                key = words[i + 1].rstrip(".,;:")
                if key:
                    prefs.setdefault("avoid_patterns", []).append(key)

    if "always" in fb_lower or "prefer" in fb_lower:
        words = fb_lower.split()
        for i, w in enumerate(words):
            if w in ("always", "prefer", "always do") and i + 1 < len(words):
                key = words[i + 1].rstrip(".,;:")
                if key:
                    prefs.setdefault("prefer_patterns", []).append(key)

    # Store learned preferences
    _save_preferences(prefs)

    return prefs


def get_preferences() -> Dict[str, Any]:
    """Return the current learned preferences dict."""
    return _load_preferences()


def update_preference(key: str, value: Any) -> None:
    """Manually set a preference value.

    Parameters
    ----------
    key : str
        Preference key.
    value : Any
        Preference value.
    """
    prefs = _load_preferences()
    prefs[key] = value
    _save_preferences(prefs)