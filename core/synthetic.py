"""Generador de graficos sinteticos estilo IQ Option (para demo y tests).

No es una captura real del broker: sirve para probar el detector y para que la
interfaz tenga una vista previa al abrirla por primera vez.
"""

from __future__ import annotations

import random
from typing import Dict, List, Sequence

import cv2
import numpy as np

GREEN = (113, 204, 46)   # BGR de #2ecc71
RED = (60, 76, 231)      # BGR de #e74c3c
BG = (26, 16, 12)        # BGR de #0c101a
GRID = (58, 40, 26)
TEXT = (235, 235, 235)
MUTED = (150, 150, 150)
GOLD = (39, 155, 197)
BLUE = (240, 140, 60)


def _candle(o: int, c: int, h: int, l: int, bull: bool) -> Dict[str, float]:
    return {"open": float(o), "close": float(c), "high": float(h), "low": float(l), "bullish": bull}


DEMO_CANDLES: List[Dict[str, float]] = [
    _candle(452, 418, 408, 470, True),
    _candle(418, 440, 405, 452, False),
    _candle(440, 408, 398, 458, True),
    _candle(408, 372, 360, 420, True),
    _candle(372, 402, 352, 412, False),
    _candle(402, 362, 350, 410, True),
    _candle(362, 330, 320, 372, True),
]


def _random_candles(count: int, seed: int = 7) -> List[Dict[str, float]]:
    rng = random.Random(seed)
    candles: List[Dict[str, float]] = []
    price = 380.0
    for _ in range(count):
        move = rng.uniform(-38, 38)
        open_y = price
        close_y = max(140.0, min(600.0, price + move))
        high_y = max(120.0, min(open_y, close_y) - rng.uniform(4, 22))
        low_y = min(620.0, max(open_y, close_y) + rng.uniform(4, 22))
        bull = close_y < open_y
        candles.append(_candle(open_y, close_y, high_y, low_y, bull))
        price = close_y
    return candles


def render_chart(
    candles: Sequence[Dict[str, float]],
    width: int = 1280,
    height: int = 720,
    *,
    title: str = "EUR/USD (OTC)",
    broker: str = "IQ OPTION",
    show_demo_badge: bool = True,
) -> np.ndarray:
    img = np.full((height, width, 3), BG, dtype=np.uint8)

    # Rejilla del grafico
    for x in range(0, width, 96):
        cv2.line(img, (x, 0), (x, height), GRID, 1)
    for y in range(0, height, 84):
        cv2.line(img, (0, y), (width, y), GRID, 1)

    # Barra superior estilo terminal
    cv2.rectangle(img, (0, 0), (width, 58), (20, 13, 10), -1)
    cv2.line(img, (0, 58), (width, 58), (60, 45, 30), 1)
    cv2.putText(img, title, (26, 37), cv2.FONT_HERSHEY_DUPLEX, 0.92, TEXT, 1, cv2.LINE_AA)
    cv2.putText(img, "OTC", (26 + len(title) * 17, 37), cv2.FONT_HERSHEY_DUPLEX, 0.8, GOLD, 2, cv2.LINE_AA)
    cv2.putText(img, broker, (width - 300, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.62, GOLD, 1, cv2.LINE_AA)
    cv2.putText(img, "1 min  |  cuenta DEMO", (width - 300, 52), cv2.FONT_HERSHEY_SIMPLEX, 0.42, MUTED, 1, cv2.LINE_AA)

    if show_demo_badge:
        cv2.rectangle(img, (width // 2 - 92, 18), (width // 2 + 92, 46), (12, 8, 6), -1)
        cv2.rectangle(img, (width // 2 - 92, 18), (width // 2 + 92, 46), (133, 42, 255), 1)
        cv2.putText(img, "GRAFICO SINTETICO", (width // 2 - 80, 37), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (180, 170, 255), 1, cv2.LINE_AA)

    # Eje de precio a la derecha
    axis_x = width - 104
    cv2.line(img, (axis_x, 58), (axis_x, height), (50, 38, 26), 1)
    last_close = candles[-1]["close"] if candles else 300
    for i, y in enumerate(range(90, height - 30, 84)):
        price = 1.0920 - i * 0.0012
        cv2.putText(img, f"{price:.4f}", (axis_x + 12, y + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.42, MUTED, 1, cv2.LINE_AA)

    # Velas
    count = max(1, len(candles))
    area_left, area_right = 90, axis_x - 40
    period = (area_right - area_left) / float(count)
    body_width = max(8, min(30, int(period * 0.56)))

    for i, candle in enumerate(candles):
        cx = int(area_left + period * (i + 0.5))
        x0, x1 = cx - body_width // 2, cx + body_width // 2
        color = GREEN if candle["bullish"] else RED
        open_y = int(candle["open"])
        close_y = int(candle["close"])
        high_y = int(candle["high"])
        low_y = int(candle["low"])
        cv2.line(img, (cx, high_y), (cx, low_y), color, 2, cv2.LINE_AA)
        cv2.rectangle(img, (x0, min(open_y, close_y)), (x1, max(open_y, close_y)), color, -1)
        cv2.rectangle(img, (x0, min(open_y, close_y)), (x1, max(open_y, close_y)), color, 1)

    # Linea de ultimo precio punteada (azul, no interfiere con las mascaras)
    y_last = int(last_close)
    for x in range(area_left, axis_x + 4, 18):
        cv2.line(img, (x, y_last), (min(axis_x, x + 9), y_last), BLUE, 1)
    cv2.rectangle(img, (axis_x + 2, y_last - 11), (width - 4, y_last + 11), (150, 90, 30), -1)
    cv2.putText(img, f"{1.0920 - (y_last - 90) * 0.0012 / 84 - 0.0012:.4f}", (axis_x + 8, y_last + 5),
                cv2.FONT_HERSHEY_SIMPLEX, 0.44, (255, 255, 255), 1, cv2.LINE_AA)

    # Marca de agua y pie
    cv2.putText(img, "PINKU OCR - vista sintetica para calibracion", (26, height - 22),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (120, 110, 150), 1, cv2.LINE_AA)
    cv2.putText(img, "NO ES UNA CAPTURA REAL - SOLO DEMO", (width - 340, height - 22),
                cv2.FONT_HERSHEY_SIMPLEX, 0.42, (120, 110, 150), 1, cv2.LINE_AA)

    return img


def demo_chart() -> np.ndarray:
    return render_chart(DEMO_CANDLES)


def random_chart(count: int = 8, seed: int = 7) -> np.ndarray:
    return render_chart(_random_candles(count, seed), show_demo_badge=False)
