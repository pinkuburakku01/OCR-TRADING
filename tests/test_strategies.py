from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.detector import Candle  # noqa: E402
from core.strategies import run_strategies  # noqa: E402


def candle(o: float, h: float, l: float, c: float, bullish: bool = None) -> Candle:
    if bullish is None:
        bullish = c > o
    return Candle(
        index=0, x0=0, x1=10,
        open=o, high=h, low=l, close=c,
        bullish=bullish, color="green" if bullish else "red",
        body_ratio=0.5,
        wick_up=max(0.0, h - max(o, c)),
        wick_down=max(0.0, min(o, c) - l),
    )


def find(results, key):
    return next(r for r in results if r.key == key)


class StrategyTests(unittest.TestCase):
    def test_all_strategies_return(self):
        candles = [
            candle(100, 106, 98, 104),
            candle(104, 108, 101, 102, False),
            candle(102, 107, 100, 106),
            candle(106, 110, 105, 109),
            candle(109, 112, 107, 111),
        ]
        results = run_strategies(candles)
        self.assertEqual(len(results), 10)
        for item in results:
            self.assertIn(item.direction, (-1, 0, 1))
            self.assertGreaterEqual(item.confidence, 0)
            self.assertLessEqual(item.confidence, 100)

    def test_bullish_pinbar_detected(self):
        candles = [
            candle(102, 104, 100, 101, False),
            candle(101, 103, 99, 100, False),
            candle(100, 102, 98, 99, False),
            candle(99, 101, 96, 98, False),
            candle(98, 99.5, 90, 98.8, True),
        ]
        pin = find(run_strategies(candles), "pinbar")
        self.assertEqual(pin.direction, 1)
        self.assertGreaterEqual(pin.confidence, 45)

    def test_bullish_engulfing_detected(self):
        candles = [
            candle(110, 112, 105, 107, False),
            candle(107, 109, 104, 106, False),
            candle(106, 108, 103, 104, False),
            candle(104, 107, 102, 103, False),
            candle(103, 112, 102, 111, True),
        ]
        engulf = find(run_strategies(candles), "engulfing")
        self.assertEqual(engulf.direction, 1)

    def test_trend_follows_uptrend(self):
        candles = [candle(100 + i * 3, 104 + i * 3, 99 + i * 3, 103 + i * 3) for i in range(7)]
        trend = find(run_strategies(candles), "trend")
        self.assertEqual(trend.direction, 1)

    def test_too_few_candles_returns_empty(self):
        self.assertEqual(run_strategies([candle(100, 101, 99, 100)]), [])


if __name__ == "__main__":
    unittest.main()
