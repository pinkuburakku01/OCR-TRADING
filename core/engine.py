"""Motor de consenso: detector + estrategias + calidad + anotacion visual."""

from __future__ import annotations

import base64
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

import cv2
import numpy as np

from .detector import Candle, DetectionResult, detect_candles
from .strategies import StrategyResult, run_strategies

CALL_COLOR = (125, 255, 130)   # BGR verde claro
PUT_COLOR = (133, 42, 255)     # BGR rosa/fucsia
GOLD = (39, 155, 197)          # BGR dorado
MUTED = (200, 190, 190)
DARK = (18, 8, 10)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _summary(candles: Sequence[Candle]) -> Dict[str, Any]:
    if not candles:
        return {}
    last = candles[-1]
    return {
        "open": last.open,
        "high": last.high,
        "low": last.low,
        "close": last.close,
        "bullish": last.bullish,
        "forming": last.forming,
        "body_ratio": last.body_ratio,
    }


def _consensus(strategies: List[StrategyResult], strength_gate: float):
    active = [s for s in strategies if s.direction != 0 and s.confidence > 0]
    total_weight = sum(s.weight * s.confidence for s in active)
    if not active or total_weight <= 0:
        return {
            "score": 0.0,
            "call_pct": 50.0,
            "put_pct": 50.0,
            "strength": 0.0,
            "agreement": 0.0,
            "direction": "ESPERAR",
            "active": 0,
            "bull": 0,
            "bear": 0,
        }

    signed = sum(s.weight * s.confidence * (1 if s.direction > 0 else -1) for s in active)
    score = max(-1.0, min(1.0, signed / total_weight))
    call_pct = (score + 1.0) * 50.0
    strength = abs(score) * 100.0

    winner = 1 if score > 0 else -1
    agree_weight = sum(s.weight * s.confidence for s in active if (1 if s.direction > 0 else -1) == winner)
    agreement = 100.0 * agree_weight / total_weight

    if strength < strength_gate:
        direction = "ESPERAR"
    else:
        direction = "CALL" if score > 0 else "PUT"

    return {
        "score": round(score, 4),
        "call_pct": round(call_pct, 1),
        "put_pct": round(100.0 - call_pct, 1),
        "strength": round(strength, 1),
        "agreement": round(agreement, 1),
        "direction": direction,
        "active": len(active),
        "bull": sum(1 for s in active if s.direction > 0),
        "bear": sum(1 for s in active if s.direction < 0),
    }


def _quality(consensus: Dict[str, Any], detection: DetectionResult, requested: int):
    detection_ratio = min(1.0, len(detection.candles) / max(1, requested))
    agreement = consensus["agreement"] if consensus["direction"] != "ESPERAR" else 0.0
    score = (
        0.35 * agreement
        + 0.20 * detection_ratio * 100.0
        + 0.15 * detection.width_consistency * 100.0
        + 0.15 * detection.body_quality * 100.0
        + 0.15 * detection.spacing * 100.0
    )
    score = float(max(0.0, min(100.0, score)))
    if score >= 70:
        label = "ALTA"
    elif score >= 45:
        label = "MEDIA"
    else:
        label = "BAJA"
    return {
        "score": round(score, 1),
        "label": label,
        "detection_ratio": round(detection_ratio, 3),
        "consistency": round(detection.width_consistency, 3),
        "body": round(detection.body_quality, 3),
        "spacing": round(detection.spacing, 3),
    }


def _expiry_label(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} s"
    minutes = seconds / 60.0
    if abs(minutes - round(minutes)) < 0.01:
        return f"{int(round(minutes))} min"
    return f"{minutes:.1f} min"


def _annotate(
    img: np.ndarray,
    candles: Sequence[Candle],
    signal: Dict[str, Any],
    detection: DetectionResult,
    requested: int,
) -> str:
    canvas = img.copy()
    h, w = canvas.shape[:2]

    top_h = 52
    overlay = canvas.copy()
    cv2.rectangle(overlay, (0, 0), (w, top_h), DARK, -1)
    cv2.addWeighted(overlay, 0.94, canvas, 0.06, 0, canvas)

    cv2.putText(canvas, "PINKU OCR", (14, 33), cv2.FONT_HERSHEY_DUPLEX, 0.72, GOLD, 1, cv2.LINE_AA)
    cv2.putText(canvas, "| SOLO DEMO - NO OPERA", (118, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.46, MUTED, 1, cv2.LINE_AA)
    meta = f"Velas {len(candles)}/{requested}  |  Calidad {signal['quality']} {signal['quality_score']:.0f}%"
    (mw, _), _ = cv2.getTextSize(meta, cv2.FONT_HERSHEY_SIMPLEX, 0.46, 1)
    cv2.putText(canvas, meta, (max(12, w - mw - 18), 32), cv2.FONT_HERSHEY_SIMPLEX, 0.46, MUTED, 1, cv2.LINE_AA)

    for candle in candles:
        if candle.forming:
            cv2.rectangle(canvas, (candle.x0 - 3, 54), (candle.x1 + 3, h - 1), (255, 42, 133), 1)

    # Rectangulos del cuerpo reconstruido (sin tocar el grafico original).
    for candle in candles:
        top = int(round(h - candle.high))
        bottom = int(round(h - candle.low))
        body_top = int(round(h - max(candle.open, candle.close)))
        body_bottom = int(round(h - min(candle.open, candle.close)))
        top = max(0, min(h - 1, top))
        bottom = max(0, min(h - 1, bottom))
        body_top = max(0, min(h - 1, body_top))
        body_bottom = max(0, min(h - 1, body_bottom))
        cv2.rectangle(canvas, (candle.x0, body_top), (candle.x1, body_bottom), (255, 255, 255), 1, cv2.LINE_AA)
        cv2.line(canvas, ((candle.x0 + candle.x1) // 2, top), ((candle.x0 + candle.x1) // 2, body_top), (255, 255, 255), 1)
        cv2.line(canvas, ((candle.x0 + candle.x1) // 2, body_bottom), ((candle.x0 + candle.x1) // 2, bottom), (255, 255, 255), 1)

    # Ultimo cierre como linea punteada dorada.
    if candles:
        y_close = max(0, min(h - 1, int(round(h - candles[-1].close))))
        for x in range(0, w, 14):
            cv2.line(canvas, (x, y_close), (min(w, x + 7), y_close), GOLD, 1)

    direction = signal["direction"]
    if direction == "CALL":
        badge_color, text = CALL_COLOR, f"CALL {signal['call_pct']:.0f}%"
    elif direction == "PUT":
        badge_color, text = PUT_COLOR, f"PUT {signal['put_pct']:.0f}%"
    else:
        badge_color, text = (60, 200, 240), "ESPERAR"

    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, 0.85, 2)
    x0 = max(8, w - tw - 26)
    cv2.rectangle(canvas, (x0 - 10, 58), (x0 + tw + 10, 92), DARK, -1)
    cv2.rectangle(canvas, (x0 - 10, 58), (x0 + tw + 10, 92), badge_color, 1)
    cv2.putText(canvas, text, (x0, 84), cv2.FONT_HERSHEY_DUPLEX, 0.85, badge_color, 2, cv2.LINE_AA)

    footer_h = 26
    cv2.rectangle(canvas, (0, h - footer_h), (w, h), DARK, -1)
    cv2.putText(canvas, "ANALISIS VISUAL · SIN EJECUCION DE ORDENES", (14, h - 8),
                cv2.FONT_HERSHEY_SIMPLEX, 0.42, (130, 120, 150), 1, cv2.LINE_AA)
    if candles and candles[-1].forming:
        cv2.putText(canvas, "VELA EN CURSO", (14, 70), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (255, 42, 133), 1, cv2.LINE_AA)

    # Redimensiona para que el payload no crezca demasiado.
    max_width = 880
    if w > max_width:
        scale = max_width / float(w)
        canvas = cv2.resize(canvas, (max_width, int(round(h * scale))), interpolation=cv2.INTER_AREA)

    ok, buf = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
    if not ok:
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")


def analyze_image(
    img: np.ndarray,
    *,
    source: str = "upload",
    asset: str = "EUR/USD (OTC)",
    broker: str = "IQ Option",
    timeframe: int = 60,
    candle_count: int = 7,
    min_strength: float = 15.0,
    quality_gate: float = 30.0,
    validity_seconds: int = 60,
    with_image: bool = True,
) -> Dict[str, Any]:
    candle_count = max(5, min(10, int(candle_count)))
    timeframe = max(1, int(timeframe))
    # Una senal sirve para la vela siguiente: nunca vale mas que una vela.
    validity_seconds = max(1, min(int(validity_seconds), timeframe))
    started = time.perf_counter()
    detection = detect_candles(img)
    scanned_at = _utc_now()
    scanned_ms = int(time.time() * 1000)

    if detection.error or not detection.candles:
        return {
            "ok": False,
            "error": detection.error or "No se detectaron velas.",
            "source": source,
            "scanned_at": scanned_at,
            "image": "",
            "hint": "Selecciona solo el area del grafico (sin botones ni menus) y evita velas grises/huecas.",
        }

    detected_total = len(detection.candles)
    if detected_total < 3:
        return {
            "ok": False,
            "error": f"Solo detecte {detected_total} vela(s). Necesito al menos 3 para calcular el consenso.",
            "source": source,
            "scanned_at": scanned_at,
            "image": "",
            "hint": "Acerca el zoom del grafico o amplia un poco la zona de captura.",
        }
    if detected_total >= 4 and detection.spacing < 0.45:
        return {
            "ok": False,
            "error": "Las columnas detectadas no tienen el espaciado de un grafico de velas.",
            "source": source,
            "scanned_at": scanned_at,
            "image": "",
            "hint": "Recorta solo el area del grafico: la zona parece incluir botones, iconos o texto de color.",
        }

    candles = detection.candles[-candle_count:]
    for i, candle in enumerate(candles):
        candle.index = i

    strategies = run_strategies(candles)
    consensus = _consensus(strategies, min_strength)
    quality = _quality(consensus, detection, candle_count)

    notes: List[str] = []
    if detected_total < candle_count:
        notes.append(f"Solo detecte {detected_total} de {candle_count} velas pedidas.")
    if detected_total > candle_count * 3:
        notes.append(f"Detecte {detected_total} columnas de color: puede haber botones o ruido dentro de la zona.")
    if detection.spacing < 0.75:
        notes.append("El espaciado entre velas es irregular: revisa la zona o el zoom.")
    if candles and candles[-1].forming:
        notes.append("La ultima vela esta en curso: el patron puede cambiar hasta que cierre.")
    if consensus["direction"] == "ESPERAR" and consensus["strength"] >= min_strength:
        notes.append("Las estrategias no se ponen de acuerdo: mejor esperar.")
    if consensus["direction"] == "ESPERAR" and consensus["strength"] < min_strength:
        notes.append("Consenso debil: no hay ventaja estadistica clara.")
    if quality["score"] < quality_gate:
        notes.append("Calidad de lectura baja: acerca el zoom o recalibra la zona.")
    if consensus["direction"] != "ESPERAR" and quality["score"] < quality_gate:
        notes.append("Senal bloqueada por el filtro de calidad (modo demo).")
        consensus["direction"] = "ESPERAR"

    final_direction = consensus["direction"]
    confidence = consensus["strength"] * (0.55 + 0.45 * quality["score"] / 100.0)

    signal = {
        "direction": final_direction,
        "strength": consensus["strength"],
        "confidence": round(confidence, 1),
        "call_pct": consensus["call_pct"],
        "put_pct": consensus["put_pct"],
        "agreement": consensus["agreement"],
        "active": consensus["active"],
        "bull": consensus["bull"],
        "bear": consensus["bear"],
        "quality": quality["label"],
        "quality_score": quality["score"],
        "expiry": _expiry_label(timeframe),
        "expiry_seconds": timeframe,
        "valid_until_ms": scanned_ms + int(validity_seconds) * 1000,
        "validity_seconds": int(validity_seconds),
        "notes": notes,
        "last": _summary(candles),
    }

    result: Dict[str, Any] = {
        "ok": True,
        "id": uuid.uuid4().hex[:12],
        "source": source,
        "scanned_at": scanned_at,
        "scanned_ms": scanned_ms,
        "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 1),
        "signal": signal,
        "quality": quality,
        "strategies": [s.to_dict() for s in strategies],
        "candles": [c.to_dict() for c in candles],
        "meta": {
            "asset": asset,
            "broker": broker,
            "timeframe": timeframe,
            "candle_count": candle_count,
            "detected_total": detected_total,
            "analyzed": len(candles),
            "image_width": detection.image_width,
            "image_height": detection.image_height,
            "demo_only": True,
        },
        "image": "",
    }

    if with_image:
        result["image"] = _annotate(img, candles, signal, detection, candle_count)

    return result
