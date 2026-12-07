"""Bateria de estrategias clasicas sobre 5-10 velas.

Cada estrategia devuelve direccion (+1 CALL / -1 PUT / 0 neutral), confianza
0-100 y una explicacion corta. El motor combina todo con pesos para producir
un consenso, nunca una orden.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Sequence

import numpy as np

from .detector import Candle


@dataclass
class StrategyResult:
    key: str
    name: str
    icon: str
    direction: int          # 1 CALL, -1 PUT, 0 neutral
    confidence: float       # 0..100
    detail: str
    weight: float

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["confidence"] = round(float(self.confidence), 1)
        data["label"] = "CALL" if self.direction > 0 else "PUT" if self.direction < 0 else "NEUTRAL"
        return data


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return float(max(low, min(high, value)))


def _ema(values: np.ndarray, period: int) -> float:
    period = max(1, min(period, len(values)))
    alpha = 2.0 / (period + 1.0)
    acc = float(values[0])
    for value in values[1:]:
        acc = alpha * float(value) + (1.0 - alpha) * acc
    return acc


def _neutral(key: str, name: str, icon: str, detail: str, weight: float) -> StrategyResult:
    return StrategyResult(key, name, icon, 0, 0.0, detail, weight)


def _arrays(candles: Sequence[Candle]):
    o = np.array([c.open for c in candles], dtype=float)
    h = np.array([c.high for c in candles], dtype=float)
    l = np.array([c.low for c in candles], dtype=float)
    c = np.array([c.close for c in candles], dtype=float)
    bull = np.array([bool(c.bullish) for c in candles])
    atr = float(np.mean(np.maximum(1e-6, h - l)))
    return o, h, l, c, bull, atr


def _trend(o, h, l, c, bull, atr) -> StrategyResult:
    if len(c) < 5:
        return _neutral("trend", "Tendencia EMA", "📈", "Necesito 5 velas", 1.3)
    delta = (_ema(c, 2) - _ema(c, 4)) / max(atr, 1e-6)
    if abs(delta) < 0.015:
        return _neutral("trend", "Tendencia EMA", "📈", "EMA cruzadas: sin direccion", 1.3)
    direction = 1 if delta > 0 else -1
    conf = _clamp(36 + abs(delta) * 170, 30, 96)
    detail = f"EMA rapida {'sobre' if delta > 0 else 'bajo'} la lenta ({delta:+.2f} ATR)"
    return StrategyResult("trend", "Tendencia EMA", "📈", direction, conf, detail, 1.3)


def _momentum(o, h, l, c, bull, atr) -> StrategyResult:
    if len(c) < 4:
        return _neutral("momentum", "Momentum 3V", "⚡", "Necesito 4 velas", 1.1)
    net = (c[-1] - c[-4]) / max(atr, 1e-6)
    if abs(net) < 0.05:
        return _neutral("momentum", "Momentum 3V", "⚡", "Impulso plano", 1.1)
    direction = 1 if net > 0 else -1
    conf = _clamp(34 + abs(net) * 115, 30, 94)
    detail = f"Desplazamiento neto {net:+.2f} ATR en 3 velas"
    return StrategyResult("momentum", "Momentum 3V", "⚡", direction, conf, detail, 1.1)


def _pinbar(o, h, l, c, bull, atr) -> StrategyResult:
    rng = max(1e-6, float(h[-1] - l[-1]))
    body = abs(float(c[-1] - o[-1]))
    upper = float(h[-1] - max(o[-1], c[-1]))
    lower = float(min(o[-1], c[-1]) - l[-1])

    if lower >= rng * 0.45 and lower >= max(body * 1.6, rng * 0.15) and upper <= rng * 0.33:
        conf = _clamp(50 + (lower / rng) * 55, 45, 92)
        return StrategyResult(
            "pinbar", "Pin Bar", "🎯", 1, conf,
            f"Mecha inferior {lower / rng:.0%} del rango: rechazo de soporte", 1.0,
        )
    if upper >= rng * 0.45 and upper >= max(body * 1.6, rng * 0.15) and lower <= rng * 0.33:
        conf = _clamp(50 + (upper / rng) * 55, 45, 92)
        return StrategyResult(
            "pinbar", "Pin Bar", "🎯", -1, conf,
            f"Mecha superior {upper / rng:.0%} del rango: rechazo de resistencia", 1.0,
        )
    return _neutral("pinbar", "Pin Bar", "🎯", "Sin mecha dominante", 1.0)


def _engulfing(o, h, l, c, bull, atr) -> StrategyResult:
    if len(c) < 2:
        return _neutral("engulfing", "Envolvente", "🕯️", "Necesito 2 velas", 1.2)
    prev_top = max(o[-2], c[-2])
    prev_bottom = min(o[-2], c[-2])
    last_top = max(o[-1], c[-1])
    last_bottom = min(o[-1], c[-1])
    body_prev = max(1e-6, prev_top - prev_bottom)
    body_last = last_top - last_bottom
    if bull[-1] and not bull[-2] and last_bottom <= prev_bottom and last_top >= prev_top:
        conf = _clamp(62 + (body_last / body_prev) * 18, 60, 94)
        return StrategyResult("engulfing", "Envolvente", "🕯️", 1, conf,
                              "Envolvente alcista: el cuerpo cubre la vela roja previa", 1.2)
    if (not bull[-1]) and bull[-2] and last_top >= prev_top and last_bottom <= prev_bottom:
        conf = _clamp(62 + (body_last / body_prev) * 18, 60, 94)
        return StrategyResult("engulfing", "Envolvente", "🕯️", -1, conf,
                              "Envolvente bajista: el cuerpo cubre la vela verde previa", 1.2)
    return _neutral("engulfing", "Envolvente", "🕯️", "Sin patron de envolvente", 1.2)


def _close_strength(o, h, l, c, bull, atr) -> StrategyResult:
    rng = max(1e-6, float(h[-1] - l[-1]))
    pos = float(c[-1] - l[-1]) / rng
    if pos >= 0.66:
        conf = _clamp(30 + (pos - 0.5) * 130, 25, 88)
        return StrategyResult("close", "Fuerza de cierre", "💪", 1, conf,
                              f"Cierre en el {pos:.0%} alto de la vela (compradores)", 0.8)
    if pos <= 0.34:
        conf = _clamp(30 + (0.5 - pos) * 130, 25, 88)
        return StrategyResult("close", "Fuerza de cierre", "💪", -1, conf,
                              f"Cierre en el {pos:.0%} bajo de la vela (vendedores)", 0.8)
    return _neutral("close", "Fuerza de cierre", "💪", "Cierre en el centro de la vela", 0.8)


def _rsi(o, h, l, c, bull, atr) -> StrategyResult:
    if len(c) < 4:
        return _neutral("rsi", "RSI tactico", "📊", "Necesito 4 velas", 0.9)
    diffs = np.diff(c[-(min(8, len(c))):])
    gains = np.clip(diffs, 0, None)
    losses = np.clip(-diffs, 0, None)
    avg_gain = float(np.mean(gains)) if gains.size else 0.0
    avg_loss = float(np.mean(losses)) if losses.size else 0.0
    if avg_loss <= 1e-9:
        rsi = 100.0 if avg_gain > 0 else 50.0
    else:
        rs = avg_gain / avg_loss
        rsi = 100.0 - 100.0 / (1.0 + rs)
    if rsi >= 68:
        conf = _clamp(30 + (rsi - 50) * 2.0, 25, 90)
        return StrategyResult("rsi", "RSI tactico", "📊", -1, conf,
                              f"RSI {rsi:.0f}: sobrecompra, riesgo de retroceso", 0.9)
    if rsi <= 32:
        conf = _clamp(30 + (50 - rsi) * 2.0, 25, 90)
        return StrategyResult("rsi", "RSI tactico", "📊", 1, conf,
                              f"RSI {rsi:.0f}: sobreventa, riesgo de rebote", 0.9)
    return _neutral("rsi", "RSI tactico", "📊", f"RSI {rsi:.0f}: zona neutral", 0.9)


def _support_resistance(o, h, l, c, bull, atr) -> StrategyResult:
    hi = float(np.max(h))
    lo = float(np.min(l))
    span = max(1e-6, hi - lo)
    pos = float(c[-1] - lo) / span
    if pos >= 0.80:
        conf = _clamp(42 + (pos - 0.80) * 180, 40, 86)
        return StrategyResult("levels", "Soporte/Resistencia", "🧱", -1, conf,
                              f"Precio en el {pos:.0%} del rango: techo reciente", 1.2)
    if pos <= 0.20:
        conf = _clamp(42 + (0.20 - pos) * 180, 40, 86)
        return StrategyResult("levels", "Soporte/Resistencia", "🧱", 1, conf,
                              f"Precio en el {pos:.0%} del rango: suelo reciente", 1.2)
    return _neutral("levels", "Soporte/Resistencia", "🧱", f"Precio en zona media ({pos:.0%})", 1.2)


def _streak(o, h, l, c, bull, atr) -> StrategyResult:
    count = 1
    for i in range(len(bull) - 2, -1, -1):
        if bull[i] == bull[-1]:
            count += 1
        else:
            break
    if count < 3:
        return _neutral("streak", "Racha", "🔥", f"Racha actual: {count} vela(s)", 0.7)
    direction = -1 if bull[-1] else 1
    conf = _clamp(34 + count * 8, 34, 76)
    side = "alcistas" if bull[-1] else "bajistas"
    return StrategyResult("streak", "Racha", "🔥", direction, conf,
                          f"{count} velas {side} seguidas: posible agotamiento", 0.7)


def _star3(o, h, l, c, bull, atr) -> StrategyResult:
    if len(c) < 3:
        return _neutral("star3", "Estrella 3V", "⭐", "Necesito 3 velas", 1.1)
    rng3 = max(1e-6, float(h[-3] - l[-3]))
    body3 = max(1e-6, abs(float(c[-3] - o[-3])))
    body2 = abs(float(c[-2] - o[-2]))
    body1 = abs(float(c[-1] - o[-1]))
    mid3 = (o[-3] + c[-3]) / 2.0

    if (not bull[-3]) and body2 <= body3 * 0.55 and bull[-1] and c[-1] > mid3 and body3 / rng3 > 0.35:
        conf = _clamp(58 + (body1 / body3) * 20, 55, 92)
        return StrategyResult("star3", "Estrella 3V", "⭐", 1, conf,
                              "Estrella de la manana: giro alcista confirmado", 1.1)
    if bull[-3] and body2 <= body3 * 0.55 and (not bull[-1]) and c[-1] < mid3 and body3 / rng3 > 0.35:
        conf = _clamp(58 + (body1 / body3) * 20, 55, 92)
        return StrategyResult("star3", "Estrella 3V", "⭐", -1, conf,
                              "Estrella del atardecer: giro bajista confirmado", 1.1)
    return _neutral("star3", "Estrella 3V", "⭐", "Sin patron de 3 velas", 1.1)


def _tweezers(o, h, l, c, bull, atr) -> StrategyResult:
    if len(c) < 2:
        return _neutral("tweezers", "Pinzas", "✂️", "Necesito 2 velas", 0.8)
    tol = atr * 0.16
    if abs(l[-1] - l[-2]) <= tol and bull[-1] and not bull[-2]:
        conf = _clamp(46 + (1.0 - abs(l[-1] - l[-2]) / max(tol, 1e-6)) * 28, 42, 80)
        return StrategyResult("tweezers", "Pinzas", "✂️", 1, conf,
                              "Doble suelo con mechas casi iguales (pinzas alcistas)", 0.8)
    if abs(h[-1] - h[-2]) <= tol and (not bull[-1]) and bull[-2]:
        conf = _clamp(46 + (1.0 - abs(h[-1] - h[-2]) / max(tol, 1e-6)) * 28, 42, 80)
        return StrategyResult("tweezers", "Pinzas", "✂️", -1, conf,
                              "Doble techo con mechas casi iguales (pinzas bajistas)", 0.8)
    return _neutral("tweezers", "Pinzas", "✂️", "Sin pinzas claras", 0.8)


STRATEGIES = (
    _trend,
    _momentum,
    _pinbar,
    _engulfing,
    _close_strength,
    _rsi,
    _support_resistance,
    _streak,
    _star3,
    _tweezers,
)


def run_strategies(candles: Sequence[Candle]) -> List[StrategyResult]:
    if len(candles) < 3:
        return []
    o, h, l, c, bull, atr = _arrays(candles)
    results: List[StrategyResult] = []
    for fn in STRATEGIES:
        try:
            results.append(fn(o, h, l, c, bull, atr))
        except Exception as exc:  # una estrategia rota no debe tumbar el escaneo
            key = getattr(fn, "__name__", "strategy").lstrip("_")
            results.append(_neutral(key, key.title(), "⚠️", f"Error: {exc}", 0.5))
    return results
