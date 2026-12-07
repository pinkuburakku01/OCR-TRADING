"""Captura de una region de pantalla con mss (Windows, multi-monitor)."""

from __future__ import annotations

from typing import Any, Dict, Optional

import cv2
import numpy as np

from .winutil import set_dpi_aware

set_dpi_aware()


def normalize_region(region: Optional[Dict[str, Any]]) -> Optional[Dict[str, int]]:
    if not region:
        return None
    try:
        out = {
            "left": int(region["left"]),
            "top": int(region["top"]),
            "width": int(region["width"]),
            "height": int(region["height"]),
        }
    except (KeyError, TypeError, ValueError):
        return None
    if out["width"] < 20 or out["height"] < 20:
        return None
    return out


def grab_region(region: Dict[str, Any]) -> np.ndarray:
    bbox = normalize_region(region)
    if not bbox:
        raise ValueError("Region invalida. Vuelve a calibrar la zona del grafico.")

    try:
        import mss

        factory = getattr(mss, "MSS", mss.mss)
        with factory() as sct:
            shot = sct.grab(bbox)
            frame = np.asarray(shot, dtype=np.uint8)
    except Exception as exc:  # mss puede fallar en sesiones sin escritorio
        raise RuntimeError(f"No pude capturar la pantalla: {exc}") from exc

    if frame.ndim != 3 or frame.shape[2] not in (3, 4):
        raise RuntimeError("La captura no tiene un formato de imagen valido.")
    if frame.shape[2] == 4:
        frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
    return frame
