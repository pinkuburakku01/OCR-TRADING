from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.detector import detect_candles  # noqa: E402
from core.engine import analyze_image  # noqa: E402
from core.synthetic import DEMO_CANDLES, demo_chart, random_chart, render_chart  # noqa: E402


class DetectorTests(unittest.TestCase):
    def test_demo_chart_detects_all_candles(self):
        result = detect_candles(demo_chart())
        self.assertIsNone(result.error)
        self.assertEqual(len(result.candles), len(DEMO_CANDLES))
        self.assertGreater(result.width_consistency, 0.75)

    def test_bullish_flags_match_source(self):
        result = detect_candles(demo_chart())
        expected = [c["bullish"] for c in DEMO_CANDLES]
        self.assertEqual([c.bullish for c in result.candles], expected)

    def test_ohlc_consistency(self):
        result = detect_candles(demo_chart())
        for candle in result.candles:
            self.assertGreaterEqual(candle.high, max(candle.open, candle.close))
            self.assertLessEqual(candle.low, min(candle.open, candle.close))
            self.assertGreater(candle.x1, candle.x0)
            self.assertGreater(candle.body_ratio, 0.0)

    def test_random_charts_still_detect(self):
        for seed in range(10):
            result = detect_candles(random_chart(8, seed=seed))
            self.assertIsNone(result.error, msg=f"seed={seed}")
            self.assertGreaterEqual(len(result.candles), 6, msg=f"seed={seed}")

    def test_blank_image_reports_error(self):
        import numpy as np

        result = detect_candles(np.zeros((300, 400, 3), dtype=np.uint8))
        self.assertIsNotNone(result.error)
        self.assertEqual(result.candles, [])

    def test_hammer_wick_is_measured(self):
        candles = [
            {"open": 420, "close": 416, "high": 410, "low": 430, "bullish": True},
            {"open": 416, "close": 422, "high": 410, "low": 430, "bullish": False},
            {"open": 422, "close": 414, "high": 408, "low": 430, "bullish": True},
            {"open": 414, "close": 420, "high": 408, "low": 430, "bullish": False},
            {"open": 404, "close": 398, "high": 392, "low": 440, "bullish": True},
        ]
        img = render_chart(candles)
        result = detect_candles(img)
        self.assertIsNone(result.error)
        self.assertEqual(len(result.candles), 5)
        last = result.candles[-1]
        self.assertTrue(last.bullish)
        self.assertGreater(last.wick_down, last.wick_up * 2)

        analysis = analyze_image(img, candle_count=5, source="test")
        pinbar = next(s for s in analysis["strategies"] if s["key"] == "pinbar")
        self.assertEqual(pinbar["direction"], 1)


class EngineTests(unittest.TestCase):
    def test_analysis_shape(self):
        data = analyze_image(demo_chart(), candle_count=7, source="test")
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["strategies"]), 10)
        self.assertEqual(len(data["candles"]), 7)
        self.assertAlmostEqual(data["signal"]["call_pct"] + data["signal"]["put_pct"], 100.0, places=1)
        self.assertIn(data["signal"]["direction"], ("CALL", "PUT", "ESPERAR"))
        self.assertTrue(data["image"].startswith("data:image/jpeg;base64,"))
        self.assertTrue(data["meta"]["demo_only"])

    def test_last_n_candles(self):
        data = analyze_image(demo_chart(), candle_count=5, source="test")
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["candles"]), 5)
        self.assertEqual(data["meta"]["analyzed"], 5)

    def test_validity_never_exceeds_timeframe(self):
        data = analyze_image(demo_chart(), timeframe=60, validity_seconds=300, source="test", with_image=False)
        self.assertEqual(data["signal"]["validity_seconds"], 60)
        data = analyze_image(demo_chart(), timeframe=300, validity_seconds=120, source="test", with_image=False)
        self.assertEqual(data["signal"]["validity_seconds"], 120)

    def test_settings_clamp_validity(self):
        from core.config import _sanitize
        s = _sanitize({"timeframe": 60, "validity_seconds": 300})
        self.assertEqual(s["validity_seconds"], 60)


if __name__ == "__main__":
    unittest.main()
