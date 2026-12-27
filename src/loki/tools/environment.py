"""Real-time weather, weather-map, and marine/tide tools.

All three tools are 100% free and need no API key: they use the Open-Meteo
public APIs over :mod:`httpx` and push structured glassmorphic widget cards
to the Cinematic Stage HUD via :mod:`loki.core.hud_bus`.

Endpoints
---------
Geocoding  : https://geocoding-api.open-meteo.com/v1/search
Forecast   : https://api.open-meteo.com/v1/forecast
Marine     : https://marine-api.open-meteo.com/v1/marine
Windy embed: https://embed.windy.com/embed.html?... (live weather map)
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

from ..core.guardrails import ToolResult
from ..core.hud_bus import emit_widget

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
MARINE_URL = "https://marine-api.open-meteo.com/v1/marine"

WINDY_EMBED = (
    "https://embed.windy.com/embed.html?type=map&location=coordinates"
    "&metricRain=mm&metricTemp=c&metricWind=km/h&zoom=8&overlay=wind"
)

HTTP_TIMEOUT = 8.0

_DEFAULT_CITY_ENV = "LOKI_WEATHER_CITY"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _default_location() -> str:
    """Resolve ``location="auto"`` to the configured city (or Mumbai)."""
    if os.path.isdir(os.path.expanduser("~/.loki")):
        prefs = Path.home() / ".loki" / "PREFERENCES.md"
        if prefs.exists():
            try:
                text = prefs.read_text(encoding="utf-8")
                m = re.search(r"(?i)weather\s*(?:city|location)\s*[:=]\s*([^\n|]+)", text)
                if m and m.group(1).strip():
                    return m.group(1).strip()[:80]
            except OSError:
                pass
    return os.environ.get(_DEFAULT_CITY_ENV, "Mumbai").strip() or "Mumbai"


def _resolve(location: str) -> tuple[str, float, float, str]:
    """Resolve a location name to (label, lat, lon, country)."""
    query = (location or "auto").strip()
    if query.lower() in ("auto", "current", ""):
        query = _default_location()
    params = {"name": query, "count": 1, "language": "en", "format": "json"}
    resp = httpx.get(GEOCODING_URL, params=params, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    results = data.get("results") or []
    if not results:
        raise LookupError(f"Location not found: {query}")
    place = results[0]
    label = place.get("name") or query
    if place.get("admin1"):
        label = f"{label}, {place['admin1']}"
    elif place.get("country"):
        label = f"{label}, {place['country']}"
    return (
        label,
        float(place["latitude"]),
        float(place["longitude"]),
        str(place.get("timezone", "")),
    )


def _forecast(lat: float, lon: float, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    params: dict[str, Any] = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m,wind_direction_10m,relative_humidity_2m",
        "daily": "temperature_2m_max,temperature_2m_min,weather_code",
        "timezone": "auto",
        "forecast_days": 1,
    }
    if extra:
        params.update(extra)
    resp = httpx.get(FORECAST_URL, params=params, timeout=HTTP_TIMEOUT)
    resp.raise_for_status()
    return resp.json()


def _condition(code: int | float | None) -> str:
    """Map WMO weather code to a human readable condition."""
    code = int(code or 0)
    table = {
        0: "Clear sky",
        1: "Mainly clear",
        2: "Partly cloudy",
        3: "Overcast",
        45: "Fog",
        48: "Depositing rime fog",
        51: "Light drizzle",
        53: "Moderate drizzle",
        55: "Dense drizzle",
        56: "Light freezing drizzle",
        57: "Dense freezing drizzle",
        61: "Slight rain",
        63: "Moderate rain",
        65: "Heavy rain",
        66: "Light freezing rain",
        67: "Heavy freezing rain",
        71: "Slight snow",
        73: "Moderate snow",
        75: "Heavy snow",
        77: "Snow grains",
        80: "Slight rain showers",
        81: "Moderate rain showers",
        82: "Violent rain showers",
        85: "Slight snow showers",
        86: "Heavy snow showers",
        95: "Thunderstorm",
        96: "Thunderstorm with slight hail",
        99: "Thunderstorm with heavy hail",
    }
    return table.get(code, "Unknown conditions")


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


def get_weather(location: str = "auto") -> ToolResult:
    """Live current conditions + today's high/low, pushed as a stage widget."""
    try:
        label, lat, lon, _tz = _resolve(location)
        data = _forecast(lat, lon)
        current = (data.get("current") or {}).get("temperature_2m")
        feels = (data.get("current") or {}).get("apparent_temperature")
        code = (data.get("current") or {}).get("weather_code")
        wind = (data.get("current") or {}).get("wind_speed_10m")
        daily = data.get("daily") or {}
        dates = daily.get("time") or []
        idx = 0
        high = (daily.get("temperature_2m_max") or [None])[idx] if daily else None
        low = (daily.get("temperature_2m_min") or [None])[idx] if daily else None

        emit_widget(
            title="CURRENT CONDITIONS",
            subtitle=f"{label} · now",
            rows=[
                {
                    "icon": "thermometer",
                    "label": "Temp",
                    "value": f"{current:.1f}°C" if isinstance(current, (int, float)) else "--",
                    "detail": f"feels like {feels:.1f}°C" if isinstance(feels, (int, float)) else "",
                },
                {
                    "icon": "cloud.sun",
                    "label": "Conditions",
                    "value": _condition(code),
                    "detail": f"wind {wind:.0f} km/h" if isinstance(wind, (int, float)) else "",
                },
                {
                    "icon": "sun.max",
                    "label": "High",
                    "value": f"{high:.1f}°C" if isinstance(high, (int, float)) else "--",
                    "detail": f"Low {low:.1f}°C" if isinstance(low, (int, float)) else "",
                },
            ],
        )
        summary = (
            f"{label}: {_condition(code)} right now, {current:.1f} degrees Celsius"
            if isinstance(current, (int, float))
            else f"{label}: conditions unavailable"
        )
        summary += f", today's high {high:.1f} and low {low:.1f} degrees." if isinstance(high, (int, float)) and isinstance(low, (int, float)) else "."
        return ToolResult(ok=True, output=summary)
    except LookupError as e:
        return ToolResult(ok=False, error_type="not_found", output=str(e), fix_hint="Try a different city name.")
    except Exception as e:  # pragma: no cover - network dependent
        return ToolResult(ok=False, error_type="network_error", output=str(e), fix_hint="Check your internet connection.")


def show_weather_map(location: str = "auto") -> ToolResult:
    """Embed a live Windy weather map for the location (no widget title clash)."""
    try:
        label, lat, lon, _tz = _resolve(location)
        embed = (
            f"{WINDY_EMBED}&lat={lat:.4f}&lon={lon:.4f}"
            f"&zoom=8&overlay=wind&metricTemp=c&metricWind=km/h&metricRain=mm"
        )
        emit_widget(
            title="LIVE WEATHER MAP",
            subtitle=label,
            rows=[],
            media_url=embed,
            media_title=f"LIVE WIND · {label.upper()}",
        )
        return ToolResult(
            ok=True,
            output=(
                f"Live weather map for {label} opened on the Cinematic Stage "
                f"(lat {lat:.3f}, lon {lon:.3f})."
            ),
        )
    except LookupError as e:
        return ToolResult(ok=False, error_type="not_found", output=str(e), fix_hint="Try a different city name.")
    except Exception as e:  # pragma: no cover
        return ToolResult(ok=False, error_type="network_error", output=str(e), fix_hint="Check your internet connection.")


def get_marine_tides(location: str = "auto") -> ToolResult:
    """Wave height / swell / sea-surface overlay without clearing an open media URL."""
    try:
        label, lat, lon, _tz = _resolve(location)
        params = {
            "latitude": lat,
            "longitude": lon,
            "marine": "wave_height,swell_wave_height,sea_surface_temperature,wind_wave_height",
            "timezone": "auto",
            "forecast_days": 1,
        }
        resp = httpx.get(MARINE_URL, params=params, timeout=HTTP_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
        hourly = data.get("hourly") or {}
        wave = (hourly.get("wave_height") or [None])[0]
        swell = (hourly.get("swell_wave_height") or [None])[0]
        sst = (hourly.get("sea_surface_temperature") or [None])[0]
        wind_wave = (hourly.get("wind_wave_height") or [None])[0]

        emit_widget(
            title="MARINE / TIDES",
            subtitle=label,
            rows=[
                {
                    "icon": "wave",
                    "label": "Wave height",
                    "value": f"{wave:.1f} m" if isinstance(wave, (int, float)) else "--",
                    "detail": "open sea",
                },
                {
                    "icon": "water.waves",
                    "label": "Swell",
                    "value": f"{swell:.1f} m" if isinstance(swell, (int, float)) else "--",
                    "detail": f"wind waves {wind_wave:.1f} m" if isinstance(wind_wave, (int, float)) else "",
                },
                {
                    "icon": "thermometer.medium",
                    "label": "Sea surface",
                    "value": f"{sst:.1f}°C" if isinstance(sst, (int, float)) else "--",
                    "detail": "",
                },
            ],
        )
        summary = f"Marine conditions for {label}: "
        summary += f"waves {wave:.1f} m, swell {swell:.1f} m, sea surface {sst:.1f}°C." if all(isinstance(v, (int, float)) for v in (wave, swell, sst)) else "data partially unavailable."
        return ToolResult(ok=True, output=summary)
    except LookupError as e:
        return ToolResult(ok=False, error_type="not_found", output=str(e), fix_hint="Try a different coastal city name.")
    except Exception as e:  # pragma: no cover
        return ToolResult(ok=False, error_type="network_error", output=str(e), fix_hint="Check your internet connection.")


# ---------------------------------------------------------------------------
# Tool dispatch table (for AgentLoop._run_tool)
# ---------------------------------------------------------------------------

TOOL_NAMES = ("get_weather", "show_weather_map", "get_marine_tides")

_TOOL_DISPATCH: dict[str, Any] = {
    "get_weather": get_weather,
    "show_weather_map": show_weather_map,
    "get_marine_tides": get_marine_tides,
}


def run_environment_tool(tool_name: str, tool_args: dict[str, Any]) -> ToolResult:
    """Dispatch an environment tool by name (mirrors _run_tool style)."""
    fn = _TOOL_DISPATCH.get(tool_name)
    if fn is None:
        return ToolResult(ok=False, error_type="unknown_tool", output=f"Unknown environment tool: {tool_name}")
    try:
        return fn(str(tool_args.get("location", "auto")))
    except TypeError:
        return fn(tool_args.get("location", "auto"))  # type: ignore[arg-type]
    except Exception as e:  # pragma: no cover
        return ToolResult(ok=False, error_type="tool_error", output=str(e))


def is_environment_tool(tool_name: str) -> bool:
    return tool_name in _TOOL_DISPATCH


__all__ = [
    "get_weather",
    "show_weather_map",
    "get_marine_tides",
    "run_environment_tool",
    "is_environment_tool",
    "TOOL_NAMES",
    "emit_widget",
    "json",
    "quote",
    "urlparse",
]
