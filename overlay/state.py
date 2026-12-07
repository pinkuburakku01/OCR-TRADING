"""Persistencia de la posicion y el modo del widget (data/overlay.json)."""

from __future__ import annotations

import json
import os
import tempfile
from typing import Any, Dict, Optional

from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QGuiApplication

from core.config import DATA_DIR

STATE_PATH = DATA_DIR / "overlay.json"


def load_state() -> Dict[str, Any]:
    if not STATE_PATH.exists():
        return {}
    try:
        raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    state: Dict[str, Any] = {}
    for key in ("x", "y"):
        try:
            state[key] = int(raw[key])
        except (KeyError, TypeError, ValueError):
            pass
    for key in ("mini", "live"):
        if key in raw:
            state[key] = bool(raw[key])
    return state


def save_state(state: Dict[str, Any]) -> None:
    payload = {
        "x": int(state.get("x", 0) or 0),
        "y": int(state.get("y", 0) or 0),
        "mini": bool(state.get("mini", False)),
        "live": bool(state.get("live", False)),
    }
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(DATA_DIR), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
        os.replace(tmp, STATE_PATH)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def default_position(width: int, height: int, margin: int = 18) -> QPoint:
    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return QPoint(margin, margin)
    area = screen.availableGeometry()
    x = area.x() + max(margin, area.width() - int(width) - margin)
    y = area.y() + margin
    return QPoint(x, y)


def valid_position(x: int, y: int, width: int, height: int) -> bool:
    rect = QRect(int(x), int(y), int(width), int(height))
    for screen in QGuiApplication.screens():
        overlap = rect.intersected(screen.availableGeometry())
        if overlap.width() >= 80 and overlap.height() >= 60:
            return True
    return False


def restore_position(width: int, height: int, state: Dict[str, Any]) -> Optional[QPoint]:
    try:
        x = int(state["x"])
        y = int(state["y"])
    except (KeyError, TypeError, ValueError):
        return None
    if valid_position(x, y, width, height):
        return QPoint(x, y)
    return None
