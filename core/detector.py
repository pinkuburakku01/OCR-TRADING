"""Detector de velas por vision (el "OCR" de graficos).

Lee una captura de IQ Option / Quotex / cualquier grafico de velas verdes y
rojas y reconstruye OHLC por columna de pixeles. No lee texto ni usa APIs del
broker: solo analiza la imagen.

Estrategia:
  1. Mascaras HSV para cuerpos/mechas verdes y rojas.
  2. Proyeccion por columna -> agrupa columnas en velas.
  3. Separa velas pegadas buscando minimos de densidad.
  4. Por vela: mide mecha superior/inferior y cuerpo (filas anchas).
  5. Devuelve OHLC en "unidades de precio" (y invertida: arriba = mas alto).
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

# Rangos HSV (OpenCV: H 0-179, S 0-255, V 0-255)
GREEN_LO = np.array([40, 70, 60], dtype=np.uint8)
GREEN_HI = np.array([95, 255, 255], dtype=np.uint8)
RED_LO_A = np.array([0, 80, 70], dtype=np.uint8)
RED_HI_A = np.array([14, 255, 255], dtype=np.uint8)
RED_LO_B = np.array([165, 80, 70], dtype=np.uint8)
RED_HI_B = np.array([179, 255, 255], dtype=np.uint8)


@dataclass
class Candle:
    index: int
    x0: int
    x1: int
    open: float
    high: float
    low: float
    close: float
    bullish: bool
    color: str
    body_ratio: float
    wick_up: float
    wick_down: float
    forming: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DetectionResult:
    candles: List[Candle]
    image_width: int
    image_height: int
    body_quality: float          # 0..1
    width_consistency: float     # 0..1
    colored_ratio: float         # 0..1
    error: Optional[str] = None
    spacing: float = 1.0         # 0..1 regularidad del espaciado entre velas

    def to_dict(self) -> Dict[str, Any]:
        return {
            "candles": [c.to_dict() for c in self.candles],
            "image_width": self.image_width,
            "image_height": self.image_height,
            "body_quality": round(self.body_quality, 3),
            "width_consistency": round(self.width_consistency, 3),
            "colored_ratio": round(self.colored_ratio, 4),
            "spacing": round(self.spacing, 3),
            "error": self.error,
        }


def decode_image(data: bytes) -> Optional[np.ndarray]:
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    return img


def _build_masks(img: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    green = cv2.inRange(hsv, GREEN_LO, GREEN_HI)
    red = cv2.inRange(hsv, RED_LO_A, RED_HI_A) | cv2.inRange(hsv, RED_LO_B, RED_HI_B)
    # Quita motas aisladas de 1-2 px sin destruir mechas finas.
    green = cv2.medianBlur(green, 3)
    red = cv2.medianBlur(red, 3)
    return green, red


def _column_runs(active: np.ndarray, min_width: int = 2) -> List[Tuple[int, int]]:
    idx = np.flatnonzero(active)
    if idx.size == 0:
        return []
    runs: List[Tuple[int, int]] = []
    start = prev = int(idx[0])
    for value in idx[1:]:
        value = int(value)
        if value - prev <= 1:
            prev = value
        else:
            if prev - start + 1 >= min_width:
                runs.append((start, prev))
            start = prev = value
    if prev - start + 1 >= min_width:
        runs.append((start, prev))
    return runs


def _split_wide_runs(
    runs: Sequence[Tuple[int, int]], col_counts: np.ndarray, median_width: float
) -> List[Tuple[int, int]]:
    """Separa velas que quedaron conectadas por 1-2 px de antialiasing."""
    spans: List[Tuple[int, int]] = []
    for a, b in runs:
        width = b - a + 1
        if width <= median_width * 1.55 or width < 7:
            spans.append((a, b))
            continue

        pieces = max(2, int(round(width / max(3.0, median_width))))
        segment = col_counts[a : b + 1].astype(np.float64)
        # suavizado para que el minimo caiga en el "valle" entre velas
        kernel = np.ones(3) / 3.0
        smooth = np.convolve(np.pad(segment, (1, 1), mode="edge"), kernel, mode="valid")

        cuts = set()
        for j in range(1, pieces):
            target = int(round(len(segment) * j / pieces))
            lo = max(1, target - 3)
            hi = min(len(segment) - 2, target + 3)
            if hi <= lo:
                continue
            cuts.add(a + lo + int(np.argmin(smooth[lo : hi + 1])))

        edges = [a] + sorted(cuts) + [b]
        for i in range(len(edges) - 1):
            if edges[i + 1] - edges[i] >= 2:
                spans.append((edges[i], edges[i + 1]))
    return spans


def _price(image_height: int, y: float) -> float:
    return float(image_height - y)


def detect_candles(img: np.ndarray) -> DetectionResult:
    if img is None or img.size == 0:
        return DetectionResult([], 0, 0, 0.0, 0.0, 0.0, "Imagen vacia.")

    h, w = img.shape[:2]
    if w < 20 or h < 20:
        return DetectionResult([], w, h, 0.0, 0.0, 0.0, "Region demasiado pequena.")

    green, red = _build_masks(img)
    mask = cv2.bitwise_or(green, red)
    colored = int(np.count_nonzero(mask))
    colored_ratio = colored / float(w * h)

    col_counts = np.count_nonzero(mask, axis=0)
    # Una columna pertenece a una vela solo si tiene varias decenas de pixeles
    # de color (asi ignoramos lineas de precio y bordes de 1 px).
    min_col_pixels = max(2, int(round(h * 0.006)))
    active = col_counts >= min_col_pixels
    runs = _column_runs(active, min_width=2)
    if not runs:
        return DetectionResult(
            [], w, h, 0.0, 0.0, colored_ratio,
            "No encontre velas verdes/rojas. Ajusta la zona o prueba otra captura.",
        )

    # Descarta ruido (textos, bordes de botones, anuncios): una vela real tiene
    # una columna de color mucho mas alta que una letra o un borde fino.
    min_run_pixels = max(14, int(round(h * 0.035)))
    min_run_height = max(12, int(round(h * 0.03)))
    clean_runs: List[Tuple[int, int]] = []
    for a, b in runs:
        sub = mask[:, a : b + 1]
        pixels = int(np.count_nonzero(sub))
        rows = np.flatnonzero(np.count_nonzero(sub, axis=1) > 0)
        height = int(rows[-1] - rows[0] + 1) if rows.size else 0
        if pixels >= min_run_pixels and height >= min_run_height:
            clean_runs.append((a, b))
    runs = clean_runs
    if not runs:
        return DetectionResult(
            [], w, h, 0.0, 0.0, colored_ratio,
            "Solo encontre ruido de color. Recorta mejor la zona del grafico.",
        )

    widths = [b - a + 1 for a, b in runs]
    weights = [int(np.count_nonzero(mask[:, a : b + 1])) for a, b in runs]
    order = np.argsort(widths)
    cumulative = np.cumsum(np.array(weights)[order], dtype=float)
    cutoff = cumulative[-1] / 2.0
    median_width = float(widths[order[int(np.searchsorted(cumulative, cutoff))]])

    spans = _split_wide_runs(runs, col_counts, median_width)
    # Recalibra el ancho tipico y descarta artefactos.
    widths = [b - a + 1 for a, b in spans]
    median_width = float(np.median(widths)) if widths else 1.0
    spans = [s for s in spans if (s[1] - s[0] + 1) >= max(2.0, median_width * 0.4)]

    candles: List[Candle] = []
    for x0, x1 in spans:
        sub_green = green[:, x0 : x1 + 1]
        sub_red = red[:, x0 : x1 + 1]
        green_count = int(np.count_nonzero(sub_green))
        red_count = int(np.count_nonzero(sub_red))
        if green_count + red_count < 12:
            continue
        bullish = green_count >= red_count
        candle_mask = sub_green if bullish else sub_red
        rows = np.flatnonzero(np.count_nonzero(candle_mask, axis=1) > 0)
        if rows.size == 0:
            continue
        y_top = int(rows[0])
        y_bot = int(rows[-1])
        full_height = max(1, y_bot - y_top + 1)

        width = x1 - x0 + 1
        row_counts = np.count_nonzero(candle_mask, axis=1)
        body_thr = max(2, int(round(width * 0.55)))
        body_rows = np.flatnonzero(row_counts >= body_thr)
        if body_rows.size == 0:
            body_rows = np.flatnonzero(row_counts >= max(1, int(round(width * 0.30))))
        if body_rows.size == 0:
            body_rows = np.array([y_top, y_bot])

        body_top = int(body_rows[0])
        body_bot = int(body_rows[-1])
        if body_bot <= body_top:
            body_bot = min(y_bot, body_top + 1)

        if bullish:
            open_p = _price(h, body_bot)
            close_p = _price(h, body_top)
        else:
            open_p = _price(h, body_top)
            close_p = _price(h, body_bot)

        high_p = _price(h, y_top)
        low_p = _price(h, y_bot)
        high_p = max(high_p, open_p, close_p)
        low_p = min(low_p, open_p, close_p)

        body_ratio = (body_bot - body_top + 1) / float(full_height)
        forming = (x1 >= w - 18)

        candles.append(
            Candle(
                index=len(candles),
                x0=int(x0),
                x1=int(x1),
                open=round(open_p, 2),
                high=round(high_p, 2),
                low=round(low_p, 2),
                close=round(close_p, 2),
                bullish=bool(bullish),
                color="green" if bullish else "red",
                body_ratio=round(float(body_ratio), 3),
                wick_up=round(max(0.0, high_p - max(open_p, close_p)), 2),
                wick_down=round(max(0.0, min(open_p, close_p) - low_p), 2),
                forming=bool(forming and len(spans) > 0 and (x0, x1) == spans[-1]),
            )
        )

    if not candles:
        return DetectionResult(
            [], w, h, 0.0, 0.0, colored_ratio,
            "Detecte columnas pero no pude reconstruir velas. Acerca mas el zoom.",
        )

    body_quality = float(np.mean([c.body_ratio for c in candles]))
    body_quality = float(np.clip((body_quality - 0.05) / 0.55, 0.0, 1.0))
    wwidth = np.array([c.x1 - c.x0 + 1 for c in candles], dtype=float)
    consistency = 1.0 - float(np.clip(np.std(wwidth) / max(1.0, np.mean(wwidth)), 0.0, 1.0))

    centers = np.array([(c.x0 + c.x1) / 2.0 for c in candles], dtype=float)
    spacing = 1.0
    if centers.size >= 3:
        gaps = np.diff(centers)
        median_gap = float(np.median(gaps))
        if median_gap > 0:
            regular = (gaps > median_gap * 0.55) & (gaps < median_gap * 1.8)
            spacing = float(np.mean(regular))

    return DetectionResult(
        candles=candles,
        image_width=w,
        image_height=h,
        body_quality=body_quality,
        width_consistency=consistency,
        colored_ratio=colored_ratio,
        spacing=spacing,
    )
