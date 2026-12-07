"""Selector de zona con overlay Qt (multi-monitor y DPI real).

Devuelve la region en pixeles fisicos, que es lo que espera mss al capturar.
"""

from __future__ import annotations

import ctypes
import sys
from typing import Dict, List, Tuple

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QScreen,
)
from PySide6.QtWidgets import QWidget

from . import theme

_MONITORS: List[Tuple[str, QRect]] | None = None


def _windows_monitors() -> List[Tuple[str, QRect]]:
    global _MONITORS
    if _MONITORS is not None:
        return _MONITORS
    if sys.platform != "win32":
        _MONITORS = []
        return _MONITORS

    import ctypes.wintypes as wt

    class MONITORINFOEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wt.DWORD),
            ("rcMonitor", wt.RECT),
            ("rcWork", wt.RECT),
            ("dwFlags", wt.DWORD),
            ("szDevice", wt.WCHAR * 32),
        ]

    result: List[Tuple[str, QRect]] = []
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(
        ctypes.c_int, wt.HANDLE, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM
    )

    def callback(hmonitor, hdc, lprect, lparam):  # noqa: ANN001
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
            rect = QRect(
                int(info.rcMonitor.left),
                int(info.rcMonitor.top),
                int(info.rcMonitor.right - info.rcMonitor.left),
                int(info.rcMonitor.bottom - info.rcMonitor.top),
            )
            result.append((str(info.szDevice), rect))
        return 1

    try:
        user32.EnumDisplayMonitors(0, 0, callback_type(callback), 0)
    except OSError:
        result = []
    _MONITORS = result
    return _MONITORS


def _screen_geometry(screen: QScreen) -> Tuple[float, float, QPoint]:
    """Escala fisica/logica y origen fisico del monitor de esa pantalla."""
    geometry = screen.geometry()
    for device, rect in _windows_monitors():
        if device == screen.name():
            sx = rect.width() / max(1, geometry.width())
            sy = rect.height() / max(1, geometry.height())
            return sx, sy, QPoint(rect.x(), rect.y())
    dpr = float(screen.devicePixelRatio() or 1.0)
    return dpr, dpr, QPoint(round(geometry.x() * dpr), round(geometry.y() * dpr))


def dip_rect_to_physical(rect: QRect, screen: QScreen) -> Dict[str, int]:
    geometry = screen.geometry()
    sx, sy, origin = _screen_geometry(screen)
    left = origin.x() + int(round((rect.x() - geometry.x()) * sx))
    top = origin.y() + int(round((rect.y() - geometry.y()) * sy))
    width = int(round(rect.width() * sx))
    height = int(round(rect.height() * sy))
    return {"left": left, "top": top, "width": max(1, width), "height": max(1, height)}


def physical_rect_for_widget(widget: QWidget) -> Dict[str, int]:
    frame = widget.frameGeometry()
    screen = QGuiApplication.screenAt(frame.center()) or QGuiApplication.primaryScreen()
    if screen is None:
        return {"left": frame.x(), "top": frame.y(), "width": frame.width(), "height": frame.height()}
    return dip_rect_to_physical(frame, screen)


def virtual_geometry() -> QRect:
    rect: QRect | None = None
    for screen in QGuiApplication.screens():
        rect = screen.geometry() if rect is None else rect.united(screen.geometry())
    if rect is None or rect.width() <= 0 or rect.height() <= 0:
        screen = QGuiApplication.primaryScreen()
        rect = screen.geometry() if screen else QRect(0, 0, 1920, 1080)
    return rect


class RegionSelector(QWidget):
    selected = Signal(dict)
    cancelled = Signal()

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._virtual = virtual_geometry()
        self.setGeometry(self._virtual)
        self._start: QPoint | None = None
        self._current: QPoint | None = None
        self._finished = False
        self._error = ""
        self._error_timer = QTimer(self)
        self._error_timer.setSingleShot(True)
        self._error_timer.timeout.connect(self._clear_error)

    def start(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)

    def _corrected(self, point: QPoint) -> QPoint:
        return QPoint(
            max(0, min(self.width(), point.x())),
            max(0, min(self.height(), point.y())),
        )

    def _selection_rect(self) -> QRect | None:
        if self._start is None or self._current is None:
            return None
        return QRect(self._start, self._current).normalized()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.RightButton:
            self._cancel()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._start = self._corrected(event.position().toPoint())
            self._current = QPoint(self._start)
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._start is not None:
            self._current = self._corrected(event.position().toPoint())
            self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton or self._start is None:
            return
        self._current = self._corrected(event.position().toPoint())
        rect = self._selection_rect()
        if rect is None or rect.width() < 40 or rect.height() < 40:
            self._start = None
            self._current = None
            self._show_error("Mínimo 40 x 40 pixeles. Arrastra un recuadro mas grande.")
            self.update()
            return
        global_rect = rect.translated(self._virtual.topLeft())
        screen = QGuiApplication.screenAt(global_rect.center()) or QGuiApplication.primaryScreen()
        if screen is None:
            self._show_error("No pude identificar la pantalla.")
            return
        region = dip_rect_to_physical(global_rect, screen)
        if region["width"] < 40 or region["height"] < 40:
            self._show_error("La zona es demasiado pequena.")
            return
        self._finished = True
        self.selected.emit(region)
        self.close()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self._cancel()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        if not self._finished:
            self._finished = True
            self.cancelled.emit()
        super().closeEvent(event)

    def _cancel(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.cancelled.emit()
        self.close()

    def _show_error(self, text: str) -> None:
        self._error = text
        self._error_timer.start(1600)

    def _clear_error(self) -> None:
        self._error = ""
        self.update()

    def _screen_for_rect(self, rect: QRect) -> QScreen | None:
        global_rect = rect.translated(self._virtual.topLeft())
        return QGuiApplication.screenAt(global_rect.center()) or QGuiApplication.primaryScreen()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(4, 2, 10, 150))

        width = self.width()
        # Fondo tenue en las orillas para enfocar el centro.
        edge = QColor(0, 0, 0, 70)
        painter.fillRect(QRectF(0, 0, width, 16), edge)
        painter.fillRect(QRectF(0, self.height() - 16, width, 16), edge)

        self._paint_instructions(painter)

        rect = self._selection_rect()
        if rect is not None:
            self._paint_selection(painter, rect)
        if self._error:
            self._paint_error(painter)
        self._paint_footer(painter)

    def _paint_instructions(self, painter: QPainter) -> None:
        width = min(660, self.width() - 48)
        height = 84
        x = (self.width() - width) / 2.0
        y = 38.0
        box = QRectF(x, y, width, height)
        path = QPainterPath()
        path.addRoundedRect(box, 12, 12)
        painter.fillPath(path, QColor(12, 8, 20, 238))
        painter.setPen(QPen(QColor(197, 155, 39, 210), 1.2))
        painter.drawPath(path)

        font_title = theme.font(15, "display", QFont.Weight.Bold, spacing=0.4)
        font_sub = theme.font(9, "ui", QFont.Weight.Medium)
        font_hint = theme.font(8, "ui", QFont.Weight.Medium)
        painter.setFont(font_title)
        painter.setPen(QColor(theme.PINK_SOFT))
        painter.drawText(QRectF(box.left() + 18, box.top() + 12, box.width() - 36, 26),
                         Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                         "ARRASTRA UN RECUADRO SOBRE EL GRAFICO")
        painter.setFont(font_sub)
        painter.setPen(QColor(theme.GOLD_BRIGHT))
        painter.drawText(QRectF(box.left() + 18, box.top() + 40, box.width() - 36, 18),
                         Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                         "Solo las velas · evita botones, menus y el eje de precios")
        painter.setFont(font_hint)
        painter.setPen(QColor(theme.MUTED))
        painter.drawText(QRectF(box.left() + 18, box.top() + 58, box.width() - 36, 16),
                         Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                         "ESC o clic derecho para cancelar")

        # Esquinas decorativas de la caja de ayuda.
        pen = QPen(QColor(197, 155, 39, 170), 1.4)
        painter.setPen(pen)
        arm = 10
        for cx, cy, dx, dy in (
            (box.left(), box.top(), 1, 1),
            (box.right(), box.top(), -1, 1),
            (box.left(), box.bottom(), 1, -1),
            (box.right(), box.bottom(), -1, -1),
        ):
            painter.drawLine(QPoint(int(cx), int(cy)), QPoint(int(cx + dx * arm), int(cy)))
            painter.drawLine(QPoint(int(cx), int(cy)), QPoint(int(cx), int(cy + dy * arm)))

    def _paint_selection(self, painter: QPainter, rect: QRect) -> None:
        fill = QColor(255, 42, 133, 30)
        painter.fillRect(rect, fill)
        painter.setPen(QPen(QColor(theme.PINK), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)

        # Guias de precision.
        painter.setPen(QPen(QColor(241, 196, 15, 120), 1, Qt.PenStyle.DashLine))
        painter.drawLine(QPoint(0, rect.center().y()), QPoint(self.width(), rect.center().y()))
        painter.drawLine(QPoint(rect.center().x(), 0), QPoint(rect.center().x(), self.height()))

        # Esquinas doradas.
        painter.setPen(QPen(QColor(theme.GOLD_BRIGHT), 2))
        arm = 12
        for cx, cy, dx, dy in (
            (rect.left(), rect.top(), 1, 1),
            (rect.right(), rect.top(), -1, 1),
            (rect.left(), rect.bottom(), 1, -1),
            (rect.right(), rect.bottom(), -1, -1),
        ):
            painter.drawLine(QPoint(cx, cy), QPoint(cx + dx * arm, cy))
            painter.drawLine(QPoint(cx, cy), QPoint(cx, cy + dy * arm))

        screen = self._screen_for_rect(rect)
        if screen is not None:
            region = dip_rect_to_physical(rect.translated(self._virtual.topLeft()), screen)
            label = f"{region['width']} x {region['height']} px"
        else:
            label = f"{rect.width()} x {rect.height()} px"
        font = theme.font(9, "mono", QFont.Weight.Bold)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        text_width = metrics.horizontalAdvance(label) + 18
        pill = QRectF(
            rect.center().x() - text_width / 2.0,
            max(8.0, rect.top() - 28.0),
            text_width,
            22,
        )
        pill_path = QPainterPath()
        pill_path.addRoundedRect(pill, 6, 6)
        painter.fillPath(pill_path, QColor(12, 8, 20, 235))
        painter.setPen(QPen(QColor(197, 155, 39, 180), 1))
        painter.drawPath(pill_path)
        painter.setPen(QColor(theme.GOLD_BRIGHT))
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, label)

    def _paint_error(self, painter: QPainter) -> None:
        font = theme.font(10, "ui", QFont.Weight.Bold)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        width = min(self.width() - 40, metrics.horizontalAdvance(self._error) + 30)
        box = QRectF((self.width() - width) / 2.0, self.height() - 96, width, 30)
        path = QPainterPath()
        path.addRoundedRect(box, 8, 8)
        painter.fillPath(path, QColor(40, 6, 16, 240))
        painter.setPen(QPen(QColor(theme.RED), 1))
        painter.drawPath(path)
        painter.setPen(QColor(255, 210, 220))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, self._error)

    def _paint_footer(self, painter: QPainter) -> None:
        painter.setFont(theme.font(7, "ui", QFont.Weight.Bold, spacing=1.2))
        painter.setPen(QColor(139, 133, 158, 220))
        painter.drawText(
            QRectF(0, self.height() - 30, self.width(), 18),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            "PINKU OCR · CALIBRAR ZONA · SOLO DEMO",
        )
