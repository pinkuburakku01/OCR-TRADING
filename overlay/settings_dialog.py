"""Hoja de ajustes compacta del widget."""

from __future__ import annotations

from typing import Any, Dict

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.config import DEFAULT_SETTINGS, load_settings, save_settings
from . import theme
from .components import Card, IconButton
from .format import format_region

TIMEFRAMES = [
    ("30 s", 30),
    ("1 min", 60),
    ("2 min", 120),
    ("3 min", 180),
    ("5 min", 300),
    ("15 min", 900),
    ("30 min", 1800),
    ("1 hora", 3600),
]

BROKERS = ["IQ Option", "Quotex", "Pocket Option", "Deriv", "Binomo", "Olymp Trade"]


class SettingsDialog(QDialog):
    saved = Signal(dict)

    def __init__(self, parent: QWidget | None = None, settings: Dict[str, Any] | None = None) -> None:
        super().__init__(parent)
        self._original = dict(settings or load_settings())
        self._region_cleared = False
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setWindowTitle("PINKU OCR · ajustes")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        card = Card(draggable=True, shadow=True)
        outer.addWidget(card)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(6)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel("AJUSTES")
        title.setObjectName("Title")
        title.setFont(theme.font(12, "display", QFont.Weight.Bold, spacing=1.0))
        subtitle = QLabel("Solo demo · sin credenciales ni órdenes")
        subtitle.setObjectName("Subtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)
        close = IconButton("×", "Cerrar", size=24)
        close.clicked.connect(self.reject)
        header.addWidget(close)
        layout.addLayout(header)

        separator = QFrame()
        separator.setFixedHeight(1)
        separator.setStyleSheet("background: rgba(197,155,39,0.22); border: none;")
        layout.addWidget(separator)

        self.asset = QLineEdit()
        self.asset.setPlaceholderText("EUR/USD (OTC)")
        self.asset.setMaxLength(48)

        self.broker = QComboBox()
        self.broker.setEditable(True)
        self.broker.addItems(BROKERS)
        self.broker.setMaxVisibleItems(8)

        self.candles = QSpinBox()
        self.candles.setRange(5, 10)
        self.candles.setSuffix(" velas")

        self.timeframe = QComboBox()
        for label, seconds in TIMEFRAMES:
            self.timeframe.addItem(label, seconds)

        self.interval = QSpinBox()
        self.interval.setRange(3, 120)
        self.interval.setSuffix(" s")

        self.validity = QSpinBox()
        self.validity.setRange(5, 3600)
        self.validity.setSuffix(" s")

        self.strength = QSpinBox()
        self.strength.setRange(0, 100)
        self.strength.setSuffix(" %")

        self.quality = QSpinBox()
        self.quality.setRange(0, 100)
        self.quality.setSuffix(" %")

        for spin in (self.candles, self.interval, self.validity, self.strength, self.quality):
            spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            spin.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(7)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.addWidget(self._field("ACTIVO / PAR", self.asset), 0, 0, 1, 2)
        grid.addWidget(self._field("BROKER / FUENTE", self.broker), 1, 0, 1, 2)
        grid.addWidget(self._field("VELAS A LEER", self.candles), 2, 0)
        grid.addWidget(self._field("TEMPORALIDAD", self.timeframe), 2, 1)
        grid.addWidget(self._field("INTERVALO EN VIVO", self.interval), 3, 0)
        grid.addWidget(self._field("VIGENCIA DE SEÑAL", self.validity), 3, 1)
        grid.addWidget(self._field("FUERZA MÍNIMA", self.strength), 4, 0)
        grid.addWidget(self._field("CALIDAD MÍNIMA", self.quality), 4, 1)
        layout.addLayout(grid)

        self.audio = QCheckBox("Aviso sonoro cuando cambia la señal")
        layout.addWidget(self.audio)

        zone_row = QHBoxLayout()
        zone_row.setSpacing(8)
        self.zone_label = QLabel()
        self.zone_label.setObjectName("Hint")
        zone_row.addWidget(self.zone_label, 1)
        self.clear_zone = QPushButton("QUITAR ZONA")
        self.clear_zone.setObjectName("Danger")
        self.clear_zone.setFixedHeight(24)
        self.clear_zone.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_zone.clicked.connect(self._mark_region_cleared)
        zone_row.addWidget(self.clear_zone)
        layout.addLayout(zone_row)

        hint = QLabel("La zona del gráfico se calibra desde el widget con el botón ⌖ ZONA.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        cancel = QPushButton("CANCELAR")
        cancel.setObjectName("Quiet")
        cancel.setFixedHeight(30)
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton("GUARDAR")
        save.setObjectName("Primary")
        save.setFixedHeight(30)
        save.setCursor(Qt.CursorShape.PointingHandCursor)
        save.clicked.connect(self._save)
        buttons.addWidget(save)
        layout.addLayout(buttons)

        self._load(self._original)
        self.setFixedWidth(392)
        self.layout().invalidate()
        self.layout().activate()
        self.adjustSize()
        self.setFixedHeight(max(430, self.height()))
        self._center(parent)

    @staticmethod
    def _field(label: str, widget: QWidget) -> QWidget:
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        caption = QLabel(label)
        caption.setObjectName("FieldLabel")
        column.addWidget(caption)
        column.addWidget(widget)
        return box

    def _load(self, settings: Dict[str, Any]) -> None:
        self.asset.setText(str(settings.get("asset") or DEFAULT_SETTINGS["asset"]))
        broker = str(settings.get("broker") or DEFAULT_SETTINGS["broker"])
        index = self.broker.findText(broker)
        if index >= 0:
            self.broker.setCurrentIndex(index)
        else:
            self.broker.setEditText(broker)
        self.candles.setValue(int(settings.get("candle_count") or 7))
        self.interval.setValue(int(settings.get("scan_interval") or 8))
        self.validity.setValue(int(settings.get("validity_seconds") or 60))
        self.strength.setValue(int(round(float(settings.get("min_strength") or 15))))
        self.quality.setValue(int(round(float(settings.get("quality_gate") or 30))))
        self.audio.setChecked(bool(settings.get("audio", True)))
        timeframe = int(settings.get("timeframe") or 60)
        index = self.timeframe.findData(timeframe)
        if index < 0:
            self.timeframe.addItem(f"{timeframe} s", timeframe)
            index = self.timeframe.count() - 1
        self.timeframe.setCurrentIndex(index)
        self._sync_validity()
        self.timeframe.currentIndexChanged.connect(self._on_timeframe_changed)
        self._refresh_zone_label()

    def _sync_validity(self) -> None:
        # La vigencia nunca puede superar la duracion de una vela.
        timeframe = int(self.timeframe.currentData() or 60)
        self.validity.setMaximum(timeframe)
        if self.validity.value() > timeframe:
            self.validity.setValue(timeframe)

    def _on_timeframe_changed(self, _index: int) -> None:
        timeframe = int(self.timeframe.currentData() or 60)
        self.validity.setMaximum(timeframe)
        self.validity.setValue(timeframe)

    def _refresh_zone_label(self) -> None:
        if self._region_cleared:
            self.zone_label.setText("Zona: se quitará al guardar")
            self.zone_label.setStyleSheet(f"color:{theme.RED};")
            self.clear_zone.setEnabled(False)
            return
        if self._original.get("region"):
            self.zone_label.setText("Zona calibrada: " + format_region(self._original.get("region")))
            self.zone_label.setStyleSheet(f"color:{theme.GREEN};")
        else:
            self.zone_label.setText("Zona sin calibrar")
            self.zone_label.setStyleSheet(f"color:{theme.MUTED};")

    def _mark_region_cleared(self) -> None:
        self._region_cleared = True
        self._refresh_zone_label()

    def _save(self) -> None:
        payload: Dict[str, Any] = {
            "asset": self.asset.text().strip() or DEFAULT_SETTINGS["asset"],
            "broker": self.broker.currentText().strip() or DEFAULT_SETTINGS["broker"],
            "candle_count": int(self.candles.value()),
            "timeframe": int(self.timeframe.currentData() or 60),
            "scan_interval": int(self.interval.value()),
            "validity_seconds": int(self.validity.value()),
            "min_strength": float(self.strength.value()),
            "quality_gate": float(self.quality.value()),
            "audio": bool(self.audio.isChecked()),
        }
        if self._region_cleared:
            payload["region"] = None
        settings = save_settings(payload)
        self.saved.emit(settings)
        self.accept()

    def _center(self, parent: QWidget | None) -> None:
        if parent is None:
            return
        anchor = parent.frameGeometry()
        x = anchor.center().x() - self.width() // 2
        y = anchor.center().y() - self.height() // 2
        screen = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left() + 8, min(area.right() - self.width() - 8, x))
            y = max(area.top() + 8, min(area.bottom() - self.height() - 8, y))
        self.move(x, y)
