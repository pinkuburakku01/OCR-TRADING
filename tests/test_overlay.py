"""Tests del widget PySide6: formato, imagenes y flujo DEMO/captura."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from core import journal  # noqa: E402
from core.config import DEFAULT_SETTINGS  # noqa: E402
from core.synthetic import demo_chart  # noqa: E402
from overlay import theme  # noqa: E402
from overlay.format import (  # noqa: E402
    format_age,
    format_countdown,
    format_pct,
    format_region,
    source_label,
    split_seconds,
    vote_split,
)
from overlay.imageutil import bgr_to_qimage, load_image_file, qimage_to_bgr  # noqa: E402
from overlay.settings_dialog import SettingsDialog  # noqa: E402
from overlay.widget import PinkuWidget, timeframe_text  # noqa: E402


class FormatTests(unittest.TestCase):
    def test_percent_and_seconds(self):
        self.assertEqual(format_pct(65.34), "65.3")
        self.assertEqual(format_pct(None), "--")
        self.assertEqual(split_seconds(3661), (1, 1, 1))
        self.assertEqual(format_countdown(65_000), "01:05")
        self.assertEqual(format_countdown(3_600_000), "01:00:00")
        self.assertEqual(format_countdown(0), "EXPIRADA")
        self.assertEqual(format_countdown("x"), "--:--")

    def test_age_and_region(self):
        self.assertEqual(format_age(1500), "ahora")
        self.assertEqual(format_age(65_000), "hace 1 min")
        self.assertEqual(format_age(3_700_000), "hace 1 h")
        self.assertEqual(format_region(None), "sin zona")
        self.assertEqual(
            format_region({"left": 10, "top": 20, "width": 300, "height": 200}),
            "300x200 @ 10,20",
        )
        self.assertEqual(format_region({"width": "x"}), "zona invalida")

    def test_votes_and_labels(self):
        self.assertEqual(vote_split(72.5), (72.5, 27.5))
        self.assertEqual(vote_split(140), (100.0, 0.0))
        self.assertEqual(source_label("live"), "LIVE")
        self.assertEqual(source_label("upload"), "IMG")
        self.assertEqual(source_label("otro"), "—")
        self.assertEqual(timeframe_text(60), "1 min")
        self.assertEqual(timeframe_text(300), "5 min")
        self.assertEqual(timeframe_text(3600), "1 h")
        self.assertEqual(timeframe_text(45), "45 s")


class QtTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(theme.build_qss())


class ImageConversionTests(QtTestCase):
    def test_bgr_qimage_roundtrip(self):
        frame = np.zeros((9, 13, 3), dtype=np.uint8)
        frame[:, :, 0] = 12
        frame[:, :, 1] = 140
        frame[:, :, 2] = 220
        image = bgr_to_qimage(frame)
        self.assertFalse(image.isNull())
        self.assertEqual((image.width(), image.height()), (13, 9))
        back = qimage_to_bgr(image)
        self.assertIsNotNone(back)
        np.testing.assert_array_equal(back, frame)

    def test_empty_images_are_safe(self):
        self.assertTrue(bgr_to_qimage(np.array([])).isNull())
        self.assertIsNone(qimage_to_bgr(QImage()))

    def test_load_image_file_with_unicode_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gráfico_ñ.png"
            ok, buffer = cv2.imencode(".png", demo_chart())
            self.assertTrue(ok)
            buffer.tofile(str(path))
            frame = load_image_file(path)
            self.assertIsNotNone(frame)
            self.assertEqual(frame.shape[2], 3)
            self.assertGreater(frame.shape[0], 100)


class WidgetTests(QtTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.settings = dict(DEFAULT_SETTINGS)
        cls.settings["candle_count"] = 7
        cls._tmp = tempfile.TemporaryDirectory()
        cls._old_db = journal.DB_PATH
        journal.DB_PATH = Path(cls._tmp.name) / "overlay_test.db"

    @classmethod
    def tearDownClass(cls):
        journal.DB_PATH = cls._old_db
        cls._tmp.cleanup()
        super().tearDownClass()

    def _widget(self) -> PinkuWidget:
        widget = PinkuWidget(
            startup=False,
            persist=False,
            settings=dict(self.settings),
        )
        widget.show()
        self.app.processEvents()
        return widget

    def test_demo_scan_and_modes(self):
        widget = self._widget()
        try:
            self.assertEqual(widget.width(), 344)
            self.assertGreater(widget.height(), 300)
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                area = screen.availableGeometry()
                self.assertLess(
                    widget.width() * widget.height(),
                    0.30 * area.width() * area.height(),
                )
            widget.scan_demo(manual=False)
            self.app.processEvents()
            self.assertIsNotNone(widget._last_result)
            self.assertTrue(widget._last_result.get("ok"))
            self.assertIn(widget.dir_label.text(), ("CALL", "PUT", "ESPERAR"))
            self.assertEqual(widget._last_result["meta"]["candle_count"], 7)
            self.assertEqual(len(widget._last_result["candles"]), 7)
            self.assertFalse(widget._can_judge)

            widget.set_mini(True)
            self.app.processEvents()
            self.assertTrue(widget.is_mini())
            self.assertLess(widget.height(), 100)
            widget.set_mini(False)
            self.app.processEvents()
            self.assertFalse(widget.is_mini())
            self.assertGreater(widget.height(), 300)
        finally:
            widget.close()
            widget.deleteLater()
            self.app.processEvents()

    def test_upload_and_manual_result(self):
        widget = self._widget()
        try:
            with patch("overlay.widget.load_settings", return_value=dict(self.settings)):
                widget.upload_frame(demo_chart(), manual=False)
            self.app.processEvents()
            self.assertTrue(widget._can_judge)
            self.assertIsNotNone(widget._last_signal_id)
            data = journal.stats()
            self.assertEqual(data["total"], 1)
            self.assertEqual(data["pending"], 1)
            self.assertEqual(data["wins"], 0)

            widget._judge("win")
            data = journal.stats()
            self.assertEqual(data["wins"], 1)
            self.assertEqual(data["pending"], 0)

            widget._judge("win")
            data = journal.stats()
            self.assertEqual(data["wins"], 0)
            self.assertEqual(data["pending"], 1)
        finally:
            widget.close()
            widget.deleteLater()
            self.app.processEvents()

    def test_live_without_region_stays_off(self):
        widget = self._widget()
        try:
            widget.set_live(True)
            self.assertFalse(widget.is_live())
            self.assertFalse(widget._live_timer.isActive())
        finally:
            widget.close()
            widget.deleteLater()
            self.app.processEvents()

    def test_settings_dialog_loads_timeframe(self):
        for timeframe in (60, 120, 300, 900):
            dialog = SettingsDialog(None, {**self.settings, "timeframe": timeframe})
            try:
                self.assertEqual(dialog.width(), 392)
                self.assertEqual(dialog.timeframe.currentData(), timeframe)
                self.assertEqual(dialog.candles.value(), 7)
            finally:
                dialog.close()
                dialog.deleteLater()
                self.app.processEvents()

    def test_settings_dialog_validity_follows_timeframe(self):
        dialog = SettingsDialog(None, {**self.settings, "timeframe": 60, "validity_seconds": 300})
        try:
            self.assertEqual(dialog.validity.value(), 60)
            dialog.timeframe.setCurrentIndex(dialog.timeframe.findData(300))
            self.assertEqual(dialog.validity.value(), 300)
            dialog.timeframe.setCurrentIndex(dialog.timeframe.findData(60))
            self.assertEqual(dialog.validity.value(), 60)
        finally:
            dialog.close()
            dialog.deleteLater()
            self.app.processEvents()

    def test_zero_percent_is_shown(self):
        widget = self._widget()
        try:
            widget.scan_demo(manual=False)
            result = dict(widget._last_result)
            result["signal"] = {**result["signal"], "call_pct": 0.0, "put_pct": 100.0, "direction": "PUT"}
            result["meta"] = {**result["meta"], "detected_total": 12, "analyzed": 7, "candle_count": 7}
            widget._apply_result(result)
            self.assertIn("CALL 0%", widget.mini_pct.text())
            self.assertIn("PUT 100%", widget.mini_pct.text())
            self.assertIn("CALL 0.0%", widget.pct_label.text())
        finally:
            widget.close()
            widget.deleteLater()
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
