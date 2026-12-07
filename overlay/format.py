"""Formato y calculos pequenos del widget (sin dependencias de Qt)."""

from __future__ import annotations

from typing import Any, Dict, Optional


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def format_pct(value: Any, digits: int = 1) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "--"
    return f"{number:.{digits}f}"


def split_seconds(total: float) -> tuple[int, int, int]:
    seconds = max(0, int(total))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return hours, minutes, secs


def format_countdown(milliseconds: Any) -> str:
    try:
        remaining = float(milliseconds)
    except (TypeError, ValueError):
        return "--:--"
    if remaining <= 0:
        return "EXPIRADA"
    hours, minutes, secs = split_seconds(remaining / 1000.0)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_age(milliseconds: Any) -> str:
    try:
        elapsed = max(0.0, float(milliseconds) / 1000.0)
    except (TypeError, ValueError):
        return ""
    if elapsed < 2:
        return "ahora"
    if elapsed < 60:
        return f"hace {int(elapsed)} s"
    minutes = int(elapsed // 60)
    if minutes < 60:
        return f"hace {minutes} min"
    hours = minutes // 60
    return f"hace {hours} h"


def format_region(region: Optional[Dict[str, Any]]) -> str:
    if not region:
        return "sin zona"
    try:
        return (
            f"{int(region['width'])}x{int(region['height'])}"
            f" @ {int(region['left'])},{int(region['top'])}"
        )
    except (KeyError, TypeError, ValueError):
        return "zona invalida"


def vote_split(call_pct: Any) -> tuple[float, float]:
    try:
        call = clamp(float(call_pct), 0.0, 100.0)
    except (TypeError, ValueError):
        call = 50.0
    return call, 100.0 - call


def source_label(source: str) -> str:
    return {
        "live": "LIVE",
        "upload": "IMG",
        "demo": "DEMO",
    }.get(source or "", "—")


def quality_short(label: str) -> str:
    return {"ALTA": "ALTA", "MEDIA": "MEDIA", "BAJA": "BAJA"}.get(label or "", "—")
