"""Ventana flotante para revisar la ultima captura analizada."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme
from .components import Card, IconButton
from .imageutil import pixmap_from_data_url


class PreviewWindow(QWidget):
    def __init__(self, data_url: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setWindowTitle("PINKU OCR · captura")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        card = Card(draggable=True, shadow=True)
        outer.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(13, 11, 13, 11)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(6)
        title = QLabel("CAPTURA ANALIZADA")
        title.setObjectName("Title")
        title.setFont(theme.font(11, "display", QFont.Weight.Bold, spacing=0.5))
        header.addWidget(title)
        header.addStretch(1)
        close = IconButton("×", "Cerrar", size=24)
        close.clicked.connect(self.close)
        header.addWidget(close)
        layout.addLayout(header)

        subtitle_label = QLabel(subtitle or "Vista de lo que leyó el escáner")
        subtitle_label.setObjectName("Note")
        layout.addWidget(subtitle_label)

        self.image = QLabel()
        self.image.setObjectName("Capture")
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setStyleSheet(
            "QLabel#Capture { background:#05030a; border:1px solid #352c49; "
            "border-radius:8px; padding:2px; }"
        )

        pixmap = pixmap_from_data_url(data_url)
        if pixmap.isNull():
            self.image.setText("Sin captura disponible.\nRealiza un escaneo primero.")
            self.image.setMinimumSize(320, 170)
        else:
            max_w, max_h = 520, 330
            scaled = pixmap.scaled(
                max_w,
                max_h,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.image.setPixmap(scaled)
            self.image.setFixedSize(scaled.size())
        layout.addWidget(self.image, 0, Qt.AlignmentFlag.AlignHCenter)

        footer = QLabel("Solo demo · análisis visual, sin ejecución de órdenes")
        footer.setObjectName("Footer")
        footer.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(footer)

        self.adjustSize()
        self.setFixedSize(self.sizeHint())
        self._center_on_parent(parent)

    def _center_on_parent(self, parent: QWidget | None) -> None:
        if parent is None:
            return
        anchor = parent.frameGeometry()
        x = anchor.center().x() - self.width() // 2
        y = anchor.bottom() + 10
        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            if y + self.height() > area.bottom():
                y = anchor.top() - self.height() - 10
            rect = QRect(x, y, self.width(), self.height())
            x = max(area.left() + 6, min(area.right() - self.width() - 6, rect.x()))
            y = max(area.top() + 6, min(area.bottom() - self.height() - 6, rect.y()))
        self.move(x, y)
