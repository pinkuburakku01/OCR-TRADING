"""Componentes visuales reutilizables del widget."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .format import clamp, source_label


class Card(QWidget):
    """Tarjeta redondeada con borde dorado, brillo rosa y arrastre."""

    doubleClicked = Signal()

    def __init__(self, parent: QWidget | None = None, *, draggable: bool = True,
                 shadow: bool = True) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._draggable = draggable
        self._drag_offset: QPoint | None = None
        self.dragover = False
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor if draggable else Qt.CursorShape.ArrowCursor)
        if shadow:
            effect = QGraphicsDropShadowEffect(self)
            effect.setBlurRadius(26)
            effect.setOffset(0, 6)
            effect.setColor(QColor(0, 0, 0, 225))
            self.setGraphicsEffect(effect)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        path = QPainterPath()
        path.addRoundedRect(rect, 16, 16)

        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0.0, QColor("#191124"))
        gradient.setColorAt(0.52, QColor("#0e0a18"))
        gradient.setColorAt(1.0, QColor("#090611"))
        painter.fillPath(path, gradient)

        painter.save()
        painter.setClipPath(path)
        glow = QLinearGradient(0, 0, self.width(), 0)
        glow.setColorAt(0.0, QColor(255, 42, 133, 0))
        glow.setColorAt(0.5, QColor(255, 42, 133, 105))
        glow.setColorAt(1.0, QColor(255, 42, 133, 0))
        painter.fillRect(QRectF(14, 0, max(0, self.width() - 28), 2), glow)
        # Vineta inferior suave para dar profundidad al HUD.
        low = QLinearGradient(0, self.height() * 0.55, 0, self.height())
        low.setColorAt(0.0, QColor(255, 42, 133, 0))
        low.setColorAt(1.0, QColor(255, 42, 133, 12))
        painter.fillRect(QRectF(0, self.height() * 0.55, self.width(), self.height() * 0.45), low)
        painter.restore()

        border = QColor(theme.PINK if self.dragover else theme.GOLD)
        border.setAlpha(235 if self.dragover else 205)
        painter.setPen(QPen(border, 1.35 if self.dragover else 1.2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        inner = QPainterPath()
        inner.addRoundedRect(rect.adjusted(4, 4, -4, -4), 12, 12)
        painter.setPen(QPen(QColor(197, 155, 39, 42), 1))
        painter.drawPath(inner)

        # Esquinas estilo HUD.
        pen = QPen(QColor(197, 155, 39, 150), 1.4)
        painter.setPen(pen)
        r = rect.adjusted(7, 7, -7, -7)
        arm = 10
        corners = (
            (r.left(), r.top(), 1, 1),
            (r.right(), r.top(), -1, 1),
            (r.left(), r.bottom(), 1, -1),
            (r.right(), r.bottom(), -1, -1),
        )
        for x, y, dx, dy in corners:
            painter.drawLine(QPoint(int(x), int(y)), QPoint(int(x + dx * arm), int(y)))
            painter.drawLine(QPoint(int(x), int(y)), QPoint(int(x), int(y + dy * arm)))

    # La tarjeta cubre todo el widget: reenvia los eventos de arrastre al HUD.
    def dragEnterEvent(self, event) -> None:  # noqa: N802
        self.window().dragEnterEvent(event)

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self.window().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        self.window().dropEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._draggable and event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.window().move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._drag_offset is not None:
            self._drag_offset = None
            self.setCursor(Qt.CursorShape.OpenHandCursor if self._draggable else Qt.CursorShape.ArrowCursor)
            self.window().windowHandle()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class ElidedLabel(QLabel):
    """QLabel de una linea que recorta con puntos suspensivos."""

    def __init__(self, text: str = "", parent: QWidget | None = None,
                 mode: Qt.TextElideMode = Qt.TextElideMode.ElideRight) -> None:
        super().__init__(parent)
        self._full = ""
        self._mode = mode
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802
        self._full = "" if text is None else str(text)
        self.setToolTip(self._full)
        self._refresh()

    def full_text(self) -> str:
        return self._full

    def _refresh(self) -> None:
        metrics = QFontMetrics(self.font())
        width = max(12, self.width())
        super().setText(metrics.elidedText(self._full, self._mode, width))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._refresh()


class IconButton(QPushButton):
    def __init__(self, glyph: str, tooltip: str = "", parent: QWidget | None = None,
                 size: int = 24) -> None:
        super().__init__(glyph, parent)
        self.setObjectName("IconButton")
        self.setFixedSize(size, size)
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFont(theme.font(13 if size >= 24 else 12, "ui", QFont.Weight.Bold))


class VoteBar(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._call = 50.0
        self._enabled = False
        self.setFixedHeight(9)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_split(self, call_pct: float, enabled: bool = True) -> None:
        self._call = clamp(float(call_pct), 0.0, 100.0)
        self._enabled = bool(enabled)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        track = QPainterPath()
        track.addRoundedRect(rect, 4.5, 4.5)
        painter.fillPath(track, QColor("#191325"))

        inner = rect.adjusted(1.5, 1.5, -1.5, -1.5)
        path = QPainterPath()
        path.addRoundedRect(inner, 3.2, 3.2)
        painter.save()
        painter.setClipPath(path)
        if self._enabled:
            split = inner.width() * self._call / 100.0
            painter.fillRect(QRectF(inner.left(), inner.top(), split, inner.height()),
                             QColor(theme.GREEN))
            painter.fillRect(QRectF(inner.left() + split, inner.top(),
                                    inner.width() - split, inner.height()),
                             QColor(theme.PINK))
            center = inner.left() + inner.width() / 2.0
            painter.setPen(QPen(QColor(255, 255, 255, 110), 1))
            painter.drawLine(QPoint(int(center), int(inner.top() + 1)),
                             QPoint(int(center), int(inner.bottom() - 1)))
        else:
            painter.fillRect(inner, QColor(255, 255, 255, 16))
        painter.restore()

        painter.setPen(QPen(QColor(197, 155, 39, 95), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(track)


class CountdownBar(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._fraction = 0.0
        self._active = False
        self.setFixedHeight(4)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, fraction: float, active: bool = True) -> None:
        self._fraction = clamp(float(fraction), 0.0, 1.0)
        self._active = bool(active)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        track = QPainterPath()
        track.addRoundedRect(rect, 2, 2)
        painter.fillPath(track, QColor("#191325"))
        if self._active and self._fraction > 0:
            fill = QRectF(rect.left(), rect.top(), max(2.0, rect.width() * self._fraction), rect.height())
            fill_path = QPainterPath()
            fill_path.addRoundedRect(fill, 2, 2)
            color = QColor(theme.GOLD_BRIGHT if self._fraction > 0.35 else theme.PINK)
            painter.fillPath(fill_path, color)
        painter.setPen(QPen(QColor(197, 155, 39, 70), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(track)


class StatBox(QFrame):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatBox")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(0)
        self.title = QLabel(title)
        self.title.setObjectName("StatTitle")
        self.title.setFont(theme.font(7, "ui", QFont.Weight.Bold))
        self.title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.value = QLabel("—")
        self.value.setObjectName("StatValue")
        self.value.setFont(theme.font(12, "ui", QFont.Weight.Black))
        self.value.setTextFormat(Qt.TextFormat.RichText)
        self.value.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.title)
        layout.addWidget(self.value)

    def set_value(self, text: str, color: str | None = None) -> None:
        if color:
            self.value.setText(f"<span style='color:{color}'>{text}</span>")
        else:
            self.value.setText(text)

    def set_title(self, title: str) -> None:
        self.title.setText(title)


class SourceBadge(QLabel):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Source")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedHeight(17)
        self.setFont(theme.font(7, "ui", QFont.Weight.Black, spacing=0.6))
        self.set_source("")

    def set_source(self, source: str) -> None:
        self.setText(source_label(source))
        self.setProperty("source", source or "")
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()
