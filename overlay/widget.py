"""Widget persistente PINKU OCR: HUD compacto, siempre visible y modo mini."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

import cv2
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QFont,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.capture import grab_region
from core.config import ASSETS_DIR, DEMO_CHART, WEB_DIR, load_settings, save_settings
from core.engine import analyze_image
from core.journal import init_db, record_signal, set_result, stats
from core.synthetic import demo_chart
from . import theme
from .components import (
    Card,
    CountdownBar,
    ElidedLabel,
    IconButton,
    SourceBadge,
    StatBox,
    VoteBar,
)
from .format import (
    format_age,
    format_countdown,
    format_region,
    source_label,
)
from .imageutil import load_image_file, qimage_to_bgr
from .region import RegionSelector, physical_rect_for_widget
from .settings_dialog import SettingsDialog
from .state import (
    default_position,
    load_state,
    restore_position,
    save_state,
)

WIDTH = 344
OUTER_MARGIN = 11
FULL_MARGINS = (14, 12, 14, 12)
MINI_MARGINS = (12, 8, 12, 8)

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif"}


def timeframe_text(seconds: Any) -> str:
    try:
        value = int(seconds)
    except (TypeError, ValueError):
        value = 60
    if value >= 3600 and value % 3600 == 0:
        return f"{value // 3600} h"
    if value >= 60 and value % 60 == 0:
        return f"{value // 60} min"
    return f"{value} s"


def _play_alert(direction: str) -> None:
    try:
        import winsound

        if direction == "CALL":
            winsound.Beep(880, 90)
            winsound.Beep(1180, 120)
        else:
            winsound.Beep(640, 90)
            winsound.Beep(430, 130)
    except Exception:
        pass


class PinkuWidget(QWidget):
    signalChanged = Signal(dict)
    liveChanged = Signal(bool)
    miniChanged = Signal(bool)
    settingsChanged = Signal(dict)
    hideRequested = Signal()
    quitRequested = Signal()

    def __init__(
        self,
        *,
        settings: Dict[str, Any] | None = None,
        startup: bool = True,
        persist: bool = True,
        icon: QIcon | None = None,
    ) -> None:
        super().__init__(None)
        self._settings = dict(settings or load_settings())
        self._persist = bool(persist)
        self._state = load_state() if persist else {}
        self._startup = bool(startup)
        self._icon = icon
        self._initializing = True
        self._mini = False
        self._live = False
        self._busy = False
        self._startup_live = bool(self._state.get("live")) and bool(self._settings.get("region"))
        self._close_to_tray = False
        self._full_height = 460
        self._mini_height = 88
        self._selector: RegionSelector | None = None
        self._settings_dialog: SettingsDialog | None = None
        self._preview: QWidget | None = None
        self._last_result: Dict[str, Any] | None = None
        self._last_signal: Dict[str, Any] | None = None
        self._last_image: str = ""
        self._last_signal_id: str | None = None
        self._last_source = ""
        self._can_judge = False
        self._marked: str | None = None
        self._last_live_direction: str | None = None
        self._last_live_ts = 0.0
        self._last_alert_direction: str | None = None
        self._live_failures = 0
        self._hotkey_hint = ""

        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("PINKU OCR · demo")
        if icon is not None and not icon.isNull():
            self.setWindowIcon(icon)
        self.setFixedWidth(WIDTH)
        self.setAcceptDrops(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.DefaultContextMenu)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(OUTER_MARGIN, OUTER_MARGIN, OUTER_MARGIN, OUTER_MARGIN)
        outer.setSpacing(0)
        self.card = Card(draggable=True, shadow=True)
        outer.addWidget(self.card)
        self.card_layout = QVBoxLayout(self.card)
        self.card_layout.setContentsMargins(*FULL_MARGINS)
        self.card_layout.setSpacing(7)
        self.card.doubleClicked.connect(self.toggle_mini)

        self._build_full()
        self._build_mini()
        self.card_layout.addWidget(self._full_panel)
        self.card_layout.addWidget(self._mini_panel)
        self._mini_panel_hide()

        # Etiqueta flotante de mensajes breves.
        self.toast = QLabel(self.card)
        self.toast.setObjectName("Toast")
        self.toast.setFont(theme.font(8, "ui", QFont.Weight.Bold))
        self.toast.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.toast.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self.toast.hide)

        self._live_timer = QTimer(self)
        self._live_timer.timeout.connect(lambda: self._scan_live(manual=False))
        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(250)
        self._countdown_timer.timeout.connect(self._update_countdown)
        self._countdown_timer.start()

        self._state_timer = QTimer(self)
        self._state_timer.setSingleShot(True)
        self._state_timer.setInterval(500)
        self._state_timer.timeout.connect(self._save_state_now)

        QShortcut(QKeySequence("Ctrl+V"), self).activated.connect(self.paste_clipboard)

        init_db()
        self._refresh_stats()
        self._update_zone_status()
        self._refresh_header()
        self._measure_modes()
        mini = bool(self._state.get("mini"))
        self._apply_mode(mini, save=False, emit=False)
        position = None
        if self._persist:
            position = restore_position(WIDTH, self._full_height if not mini else self._mini_height, self._state)
        if position is None:
            position = default_position(WIDTH, self._mini_height if mini else self._full_height)
        self.move(position)
        self._ensure_on_screen()
        self._sync_live_button()
        self._update_judge_buttons()
        self._initializing = False

        if self._startup:
            QTimer.singleShot(420, self._startup_scan)

    # ------------------------------------------------------------------ UI
    def _make_logo(self, size: int) -> QLabel:
        label = QLabel()
        label.setFixedSize(size, size)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon = self._icon
        if icon is None:
            icon = QIcon(str(WEB_DIR / "icon.svg"))
        if not icon.isNull():
            label.setPixmap(icon.pixmap(QSize(size, size)))
        else:
            label.setText("✦")
            label.setFont(theme.font(size - 4, "display", QFont.Weight.Black))
            label.setStyleSheet(f"color:{theme.GOLD_BRIGHT};")
        return label

    def _build_full(self) -> None:
        self._full_panel = QWidget()
        layout = QVBoxLayout(self._full_panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)

        # Cabecera.
        header = QHBoxLayout()
        header.setSpacing(7)
        header.addWidget(self._make_logo(27), 0, Qt.AlignmentFlag.AlignVCenter)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.title = QLabel("PINKU OCR")
        self.title.setObjectName("Title")
        self.title.setFont(theme.font(13, "display", QFont.Weight.Bold, spacing=1.1))
        subtitle = QLabel("WIDGET · SOLO DEMO")
        subtitle.setObjectName("Subtitle")
        subtitle.setFont(theme.font(7, "ui", QFont.Weight.Bold, spacing=1.2))
        titles.addWidget(self.title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)
        self.btn_mini = IconButton("—", "Modo mini (doble clic en el widget)", size=22)
        self.btn_mini.clicked.connect(lambda: self.set_mini(not self._mini))
        self.btn_settings = IconButton("⚙", "Ajustes", size=22)
        self.btn_settings.clicked.connect(self.open_settings)
        self.btn_close = IconButton("×", "Ocultar en la bandeja", size=22)
        self.btn_close.clicked.connect(self._request_hide)
        for button in (self.btn_mini, self.btn_settings, self.btn_close):
            header.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(header)

        # Estado del activo y zona.
        status = QHBoxLayout()
        status.setSpacing(4)
        self.zone_glyph = QLabel("⌖")
        self.zone_glyph.setFixedWidth(14)
        self.zone_glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zone_glyph.setFont(theme.font(11, "ui", QFont.Weight.Bold))
        status.addWidget(self.zone_glyph)
        self.asset_label = ElidedLabel("EUR/USD (OTC) · 1 min")
        self.asset_label.setFont(theme.font(9, "ui", QFont.Weight.Medium))
        self.asset_label.setStyleSheet(f"color:{theme.TEXT};")
        self.asset_label.setFixedHeight(16)
        status.addWidget(self.asset_label, 1)
        self.source = SourceBadge()
        status.addWidget(self.source, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(status)

        # Panel de senal.
        signal_panel = QFrame()
        signal_panel.setObjectName("Panel")
        signal_layout = QVBoxLayout(signal_panel)
        signal_layout.setContentsMargins(10, 7, 10, 7)
        signal_layout.setSpacing(4)
        self.dir_label = QLabel("ESPERAR")
        self.dir_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dir_label.setFont(theme.font(25, "display", QFont.Weight.Black, spacing=1.2))
        signal_layout.addWidget(self.dir_label)
        self.pct_label = QLabel("CALL 50.0%  ·  PUT 50.0%")
        self.pct_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pct_label.setFont(theme.font(9, "ui", QFont.Weight.DemiBold))
        self.pct_label.setTextFormat(Qt.TextFormat.RichText)
        signal_layout.addWidget(self.pct_label)
        self.vote_bar = VoteBar()
        signal_layout.addWidget(self.vote_bar)
        self.note = ElidedLabel("Sin lectura todavía · calibra la zona o pulsa DEMO",
                                mode=Qt.TextElideMode.ElideRight)
        self.note.setObjectName("Note")
        self.note.setFont(theme.font(8, "ui", QFont.Weight.Medium))
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setFixedHeight(12)
        signal_layout.addWidget(self.note)
        layout.addWidget(signal_panel)

        # Metricas.
        metrics = QFrame()
        metrics.setObjectName("Panel")
        metric_layout = QHBoxLayout(metrics)
        metric_layout.setContentsMargins(5, 5, 5, 5)
        metric_layout.setSpacing(4)
        self.stat_strength = StatBox("FUERZA")
        self.stat_quality = StatBox("CALIDAD")
        self.stat_agreement = StatBox("ACUERDO")
        self.stat_candles = StatBox("VELAS")
        for box in (self.stat_strength, self.stat_quality, self.stat_agreement, self.stat_candles):
            metric_layout.addWidget(box, 1)
        layout.addWidget(metrics)

        # Vigencia.
        countdown = QHBoxLayout()
        countdown.setSpacing(4)
        self.countdown_label = QLabel("VÁLIDA --:--")
        self.countdown_label.setObjectName("Countdown")
        self.countdown_label.setFont(theme.font(9, "ui", QFont.Weight.DemiBold))
        countdown.addWidget(self.countdown_label)
        countdown.addStretch(1)
        self.age_label = QLabel("—")
        self.age_label.setObjectName("Note")
        self.age_label.setFont(theme.font(8, "ui", QFont.Weight.Medium))
        countdown.addWidget(self.age_label)
        layout.addLayout(countdown)
        self.countdown_bar = CountdownBar()
        layout.addWidget(self.countdown_bar)

        # Botones principales.
        primary = QHBoxLayout()
        primary.setSpacing(6)
        self.btn_scan = QPushButton("✦ ESCANEAR")
        self.btn_scan.setObjectName("Primary")
        self.btn_scan.setFixedHeight(34)
        self.btn_scan.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_scan.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_scan.clicked.connect(self._on_scan)
        primary.addWidget(self.btn_scan, 2)
        self.btn_live = QPushButton("EN VIVO")
        self.btn_live.setObjectName("Live")
        self.btn_live.setCheckable(True)
        self.btn_live.setFixedHeight(34)
        self.btn_live.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_live.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_live.setToolTip("Escanear la zona automáticamente")
        self.btn_live.toggled.connect(self._on_live_toggled)
        primary.addWidget(self.btn_live, 1)
        layout.addLayout(primary)

        tools = QHBoxLayout()
        tools.setSpacing(5)
        self.btn_zone = self._tool_button("⌖ ZONA", "Calibrar la zona del gráfico", self.calibrate)
        self.btn_image = self._tool_button("IMAGEN", "Subir una captura PNG/JPG", self.choose_image)
        self.btn_demo = self._tool_button("DEMO", "Cargar el gráfico sintético de prueba", lambda: self.scan_demo(manual=True))
        tools.addWidget(self.btn_zone, 1)
        tools.addWidget(self.btn_image, 1)
        tools.addWidget(self.btn_demo, 1)
        layout.addLayout(tools)

        journal = QHBoxLayout()
        journal.setSpacing(5)
        self.btn_win = QPushButton("✓ GANÉ")
        self.btn_win.setObjectName("Win")
        self.btn_win.setCheckable(True)
        self.btn_win.setFixedHeight(27)
        self.btn_win.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_win.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_win.clicked.connect(lambda: self._judge("win"))
        journal.addWidget(self.btn_win, 1)
        self.btn_loss = QPushButton("✕ PERDÍ")
        self.btn_loss.setObjectName("Loss")
        self.btn_loss.setCheckable(True)
        self.btn_loss.setFixedHeight(27)
        self.btn_loss.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_loss.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_loss.clicked.connect(lambda: self._judge("loss"))
        journal.addWidget(self.btn_loss, 1)
        layout.addLayout(journal)

        footer = QHBoxLayout()
        footer.setSpacing(4)
        disclaimer = QLabel("SOLO DEMO · NO OPERA")
        disclaimer.setObjectName("Footer")
        disclaimer.setFont(theme.font(7, "ui", QFont.Weight.Bold, spacing=1.1))
        footer.addWidget(disclaimer)
        footer.addStretch(1)
        self.stats_label = QLabel("0W · 0L · 0%")
        self.stats_label.setObjectName("JournalStats")
        self.stats_label.setFont(theme.font(8, "ui", QFont.Weight.Bold))
        self.stats_label.setToolTip("Resultados manuales: ganadas, perdidas y winrate")
        footer.addWidget(self.stats_label)
        layout.addLayout(footer)

        self._full_panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def _tool_button(self, text: str, tooltip: str, callback) -> QPushButton:  # noqa: ANN001
        button = QPushButton(text)
        button.setObjectName("Ghost")
        button.setFixedHeight(29)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setToolTip(tooltip)
        button.clicked.connect(callback)
        return button

    def _build_mini(self) -> None:
        self._mini_panel = QWidget()
        layout = QHBoxLayout(self._mini_panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        layout.addWidget(self._make_logo(19), 0, Qt.AlignmentFlag.AlignVCenter)
        labels = QVBoxLayout()
        labels.setSpacing(0)
        self.mini_dir = QLabel("ESPERAR")
        self.mini_dir.setFont(theme.font(14, "ui", QFont.Weight.Black, spacing=0.8))
        self.mini_pct = QLabel("CALL 50% · PUT 50%")
        self.mini_pct.setFont(theme.font(8, "ui", QFont.Weight.DemiBold))
        self.mini_pct.setStyleSheet(f"color:{theme.MUTED};")
        labels.addWidget(self.mini_dir)
        labels.addWidget(self.mini_pct)
        layout.addLayout(labels)
        layout.addStretch(1)
        self.mini_live = QLabel("●")
        self.mini_live.setFont(theme.font(10, "ui", QFont.Weight.Black))
        self.mini_live.setStyleSheet(f"color:{theme.PINK};")
        self.mini_live.setToolTip("En vivo activo")
        self.mini_live.hide()
        layout.addWidget(self.mini_live, 0, Qt.AlignmentFlag.AlignVCenter)
        self.mini_scan = QPushButton("✦")
        self.mini_scan.setObjectName("Primary")
        self.mini_scan.setFixedSize(30, 30)
        self.mini_scan.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mini_scan.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.mini_scan.setToolTip("Escanear ahora")
        self.mini_scan.clicked.connect(self._on_scan)
        layout.addWidget(self.mini_scan, 0, Qt.AlignmentFlag.AlignVCenter)
        self.mini_expand = IconButton("⛶", "Expandir widget", size=24)
        self.mini_expand.clicked.connect(lambda: self.set_mini(False))
        layout.addWidget(self.mini_expand, 0, Qt.AlignmentFlag.AlignVCenter)
        self._mini_panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    # -------------------------------------------------------------- geometry
    def _measure_modes(self) -> None:
        self._full_panel.show()
        self._mini_panel.hide()
        self.card_layout.setContentsMargins(*FULL_MARGINS)
        self._full_panel.layout().invalidate()
        self._full_panel.layout().activate()
        full_hint = int(self._full_panel.sizeHint().height())
        self._full_height = max(
            300,
            full_hint + FULL_MARGINS[1] + FULL_MARGINS[3] + OUTER_MARGIN * 2,
        )

        self._mini_panel.show()
        self._full_panel.hide()
        self.card_layout.setContentsMargins(*MINI_MARGINS)
        self._mini_panel.layout().invalidate()
        self._mini_panel.layout().activate()
        mini_hint = int(self._mini_panel.sizeHint().height())
        self._mini_height = max(
            70,
            mini_hint + MINI_MARGINS[1] + MINI_MARGINS[3] + OUTER_MARGIN * 2,
        )

        self._full_panel.show()
        self._mini_panel.hide()
        self.card_layout.setContentsMargins(*FULL_MARGINS)
        self.setFixedHeight(self._full_height)

    def _mini_panel_hide(self) -> None:
        self._mini_panel.hide()

    def _apply_mode(self, mini: bool, *, save: bool = True, emit: bool = True) -> None:
        mini = bool(mini)
        changed = mini != self._mini
        self._mini = mini
        self._full_panel.setVisible(not mini)
        self._mini_panel.setVisible(mini)
        self.card_layout.setContentsMargins(*(MINI_MARGINS if mini else FULL_MARGINS))
        self.setFixedHeight(self._mini_height if mini else self._full_height)
        if not mini:
            self._ensure_on_screen()
        if mini:
            self.toast.hide()
        else:
            self._place_toast()
        if changed and emit:
            self.miniChanged.emit(mini)
        if changed and save:
            self._save_state_soon()

    def set_mini(self, mini: bool) -> None:
        self._apply_mode(mini)

    def toggle_mini(self) -> None:
        self._apply_mode(not self._mini)

    def is_mini(self) -> bool:
        return self._mini

    def is_live(self) -> bool:
        return self._live

    def request_live(self, value: bool) -> None:
        """Activa EN VIVO desde la bandeja, pidiendo calibracion si hace falta."""
        if value and not self._settings.get("region"):
            self._live = False
            self._sync_live_button()
            self.toast_message("Calibra la zona para activar EN VIVO", 2800)
            QTimer.singleShot(120, lambda: self.calibrate(after_live=True))
            return
        self.set_live(value, user=True)

    def persist_state(self) -> None:
        self._save_state_now()

    def _ensure_on_screen(self) -> None:
        screen = QGuiApplication.screenAt(self.frameGeometry().center()) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        x, y = self.x(), self.y()
        height = self.height()
        width = self.width()
        if x + width > area.right():
            x = area.right() - width
        if y + height > area.bottom():
            y = area.bottom() - height
        if x < area.left():
            x = area.left()
        if y < area.top():
            y = area.top()
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        if not self._initializing:
            self._save_state_soon()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place_toast()

    def _save_state_soon(self) -> None:
        if self._persist:
            self._state_timer.start()

    def _save_state_now(self) -> None:
        if not self._persist or self._initializing:
            return
        save_state({
            "x": self.x(),
            "y": self.y(),
            "mini": self._mini,
            "live": self._live,
        })

    # --------------------------------------------------------------- labels
    def _update_zone_status(self) -> None:
        region = self._settings.get("region")
        if region:
            self.zone_glyph.setStyleSheet(f"color:{theme.GREEN};")
            self.zone_glyph.setToolTip("Zona calibrada: " + format_region(region))
        else:
            self.zone_glyph.setStyleSheet(f"color:{theme.MUTED};")
            self.zone_glyph.setToolTip("Sin zona. Pulsa ⌖ ZONA para calibrar.")

    def _refresh_header(self) -> None:
        if self._last_result and self._last_result.get("source") == "demo":
            meta = self._last_result.get("meta") or {}
            asset = meta.get("asset") or "DEMO / EUR-USD OTC"
            timeframe = meta.get("timeframe") or 60
        else:
            asset = self._settings.get("asset") or "EUR/USD (OTC)"
            timeframe = self._settings.get("timeframe") or 60
        self.asset_label.setText(f"{asset} · {timeframe_text(timeframe)}")

    def _set_direction(self, direction: str, *, error: bool = False) -> None:
        color = theme.direction_color(direction)
        self.dir_label.setText(direction)
        self.dir_label.setStyleSheet(f"color:{color};")
        self.mini_dir.setText(direction)
        self.mini_dir.setStyleSheet(f"color:{color};")
        self._set_scan_busy(False)

    def _set_pct(self, call_pct: float, put_pct: float, enabled: bool = True) -> None:
        if enabled:
            self.pct_label.setText(
                f"<span style='color:{theme.GREEN}'>CALL {call_pct:.1f}%</span>"
                f"<span style='color:{theme.MUTED}'>  ·  </span>"
                f"<span style='color:{theme.PINK}'>PUT {put_pct:.1f}%</span>"
            )
            self.mini_pct.setText(f"CALL {call_pct:.0f}% · PUT {put_pct:.0f}%")
            self.mini_pct.setStyleSheet(f"color:{theme.MUTED};")
        else:
            self.pct_label.setText(f"<span style='color:{theme.MUTED}'>Sin consenso disponible</span>")
            self.mini_pct.setText("—")
        self.vote_bar.set_split(call_pct, enabled=enabled)

    def _set_scan_busy(self, busy: bool, *, manual: bool = True) -> None:
        self.btn_scan.setEnabled(not busy)
        if manual:
            self.btn_scan.setText("LEYENDO..." if busy else "✦ ESCANEAR")
        else:
            self.btn_scan.setText("✦ ESCANEAR")

    def _update_judge_buttons(self) -> None:
        enabled = bool(self._can_judge and self._last_signal_id)
        self.btn_win.setEnabled(enabled)
        self.btn_loss.setEnabled(enabled)
        self.btn_win.setChecked(self._marked == "win")
        self.btn_loss.setChecked(self._marked == "loss")
        tip = (
            "Registrar resultado manualmente (solo demo)"
            if enabled
            else "Escanea con zona o sube una imagen para registrar el resultado"
        )
        self.btn_win.setToolTip(tip)
        self.btn_loss.setToolTip(tip)

    # ---------------------------------------------------------------- result
    def _apply_result(self, result: Dict[str, Any], *, manual: bool = False) -> None:
        signal = result.get("signal") or {}
        meta = result.get("meta") or {}
        source = result.get("source") or ""
        self._last_result = result
        self._last_signal = signal
        self._last_source = source
        self._last_image = result.get("image") or ""
        self._live_failures = 0

        direction = signal.get("direction") or "ESPERAR"
        color = theme.direction_color(direction)
        self.dir_label.setText(direction)
        self.dir_label.setStyleSheet(f"color:{color};")
        self.mini_dir.setText(direction)
        self.mini_dir.setStyleSheet(f"color:{color};")

        call_pct = float(signal["call_pct"]) if signal.get("call_pct") is not None else 50.0
        put_pct = float(signal["put_pct"]) if signal.get("put_pct") is not None else 100.0 - call_pct
        self.pct_label.setText(
            f"<span style='color:{theme.GREEN}'>CALL {call_pct:.1f}%</span>"
            f"<span style='color:{theme.MUTED}'>  ·  </span>"
            f"<span style='color:{theme.PINK}'>PUT {put_pct:.1f}%</span>"
        )
        self.mini_pct.setText(f"CALL {call_pct:.0f}% · PUT {put_pct:.0f}%")
        self.mini_pct.setStyleSheet(f"color:{theme.MUTED};")
        self.vote_bar.set_split(call_pct, enabled=True)

        strength = float(signal.get("strength") or 0.0)
        quality_label = signal.get("quality") or "—"
        quality_score = float(signal.get("quality_score") or 0.0)
        quality_color = {
            "ALTA": theme.GREEN,
            "MEDIA": theme.GOLD_BRIGHT,
            "BAJA": theme.RED,
        }.get(quality_label, theme.MUTED)
        self.stat_strength.set_value(f"{strength:.0f}", theme.GOLD_BRIGHT if strength >= 30 else theme.TEXT)
        self.stat_quality.set_value(f"{quality_label} · {quality_score:.0f}", quality_color)
        self.stat_agreement.set_value(f"{float(signal.get('agreement') or 0.0):.0f}%")
        requested = int(meta.get("candle_count") or self._settings.get("candle_count") or 7)
        detected = int(meta.get("detected_total") or len(result.get("candles") or []))
        analyzed = int(meta.get("analyzed") or min(detected, requested))
        self.stat_candles.set_value(f"{analyzed}/{requested}")
        self.stat_candles.setToolTip(
            f"Analizadas {analyzed} de {requested} pedidas · {detected} detectadas en la zona"
        )

        self.source.set_source(source)
        self._refresh_header()

        notes = [str(item) for item in (signal.get("notes") or []) if item]
        if notes:
            note_text = notes[0]
        elif source == "demo":
            note_text = "Gráfico sintético de demostración"
        else:
            note_text = "Lectura estable · sin avisos"
        self.note.setText(note_text)
        self.note.setStyleSheet(f"color:{theme.MUTED};")
        self.note.setToolTip(" · ".join(notes) if notes else note_text)

        self._update_countdown()
        self._update_judge_buttons()
        self.signalChanged.emit(result)
        if manual:
            self._maybe_alert(result, manual=True)

    def _show_error(self, error: str, hint: str = "", *, source: str = "", manual: bool = False) -> None:
        self._last_signal = None
        self._last_result = None
        self._can_judge = False
        self._last_signal_id = None
        self._marked = None
        self.dir_label.setText("SIN LECTURA")
        self.dir_label.setStyleSheet(f"color:{theme.ERROR_COLOR};")
        self.mini_dir.setText("SIN LECTURA")
        self.mini_dir.setStyleSheet(f"color:{theme.ERROR_COLOR};")
        self.pct_label.setText(f"<span style='color:{theme.MUTED}'>No hay consenso</span>")
        self.mini_pct.setText("—")
        self.vote_bar.set_split(50, enabled=False)
        self.stat_strength.set_value("—")
        self.stat_quality.set_value("—")
        self.stat_agreement.set_value("—")
        self.stat_candles.set_value("—")
        self.source.set_source(source)
        self.note.setText(error)
        self.note.setStyleSheet(f"color:{theme.ERROR_COLOR};")
        self.note.setToolTip(error + (f"\n{hint}" if hint else ""))
        self.countdown_label.setText("SIN SEÑAL")
        self.countdown_label.setStyleSheet(f"color:{theme.ERROR_COLOR};")
        self.age_label.setText("—")
        self.countdown_bar.set_value(0, active=False)
        self._update_judge_buttons()
        self._refresh_header()
        if manual:
            self.toast_message(error, 3200)
        self.signalChanged.emit({"ok": False, "error": error, "source": source})

    def _update_countdown(self) -> None:
        signal = self._last_signal
        if not signal:
            self.countdown_label.setText("VÁLIDA --:--")
            self.countdown_label.setStyleSheet(f"color:{theme.MUTED};")
            self.age_label.setText("—")
            self.countdown_bar.set_value(0, active=False)
            return
        try:
            valid_until = int(signal.get("valid_until_ms") or 0)
            validity = max(1, int(signal.get("validity_seconds") or 60))
            scanned = int((self._last_result or {}).get("scanned_ms") or 0)
        except (TypeError, ValueError):
            return
        now = int(time.time() * 1000)
        remaining = valid_until - now
        age = now - scanned if scanned else 0
        self.age_label.setText(format_age(age))
        if remaining <= 0:
            self.countdown_label.setText("SEÑAL EXPIRADA")
            self.countdown_label.setStyleSheet(f"color:{theme.PINK};")
            self.countdown_bar.set_value(0, active=False)
        else:
            self.countdown_label.setText("VÁLIDA " + format_countdown(remaining))
            self.countdown_label.setStyleSheet(f"color:{theme.TEXT};")
            self.countdown_bar.set_value(remaining / (validity * 1000.0), active=True)

    # --------------------------------------------------------------- journal
    def _refresh_stats(self) -> None:
        try:
            data = stats()
            wins = int(data.get("wins") or 0)
            losses = int(data.get("losses") or 0)
            winrate = float(data.get("winrate") or 0.0)
            pending = int(data.get("pending") or 0)
            total = int(data.get("total") or 0)
            self.stats_label.setText(f"{wins}W · {losses}L · {winrate:.0f}%")
            self.stats_label.setToolTip(
                f"Ganadas: {wins} · Perdidas: {losses} · Winrate: {winrate:.1f}%\n"
                f"Señales: {total} · Pendientes: {pending}\nRegistro manual, solo demo."
            )
        except Exception:
            self.stats_label.setText("0W · 0L · 0%")

    def _store_result(self, result: Dict[str, Any], *, live: bool) -> None:
        if not result.get("ok"):
            return
        direction = result.get("signal", {}).get("direction") or "ESPERAR"
        now = time.time()
        if live:
            if direction == self._last_live_direction and now - self._last_live_ts < 45:
                self._refresh_stats()
                return
            self._last_live_direction = direction
            self._last_live_ts = now
        record_signal(result)
        self._last_signal_id = result.get("id")
        self._can_judge = True
        self._marked = None
        self._update_judge_buttons()
        self._refresh_stats()

    def _judge(self, kind: str) -> None:
        if not self._can_judge or not self._last_signal_id:
            self.toast_message("Primero escanea con zona o sube una imagen")
            return
        new_value: Optional[str] = None if self._marked == kind else kind
        if not set_result(self._last_signal_id, new_value):
            self.toast_message("No encontré esa señal en el diario")
            return
        self._marked = new_value
        self._update_judge_buttons()
        self._refresh_stats()
        if new_value == "win":
            self.toast_message("Registrado como GANADA")
        elif new_value == "loss":
            self.toast_message("Registrado como PERDIDA")
        else:
            self.toast_message("Resultado borrado")

    # ---------------------------------------------------------------- scans
    def _analyze(self, frame, source: str, settings: Dict[str, Any]) -> Dict[str, Any]:
        return analyze_image(
            frame,
            source=source,
            asset=str(settings.get("asset") or "EUR/USD (OTC)"),
            broker=str(settings.get("broker") or "IQ Option"),
            timeframe=int(settings.get("timeframe") or 60),
            candle_count=int(settings.get("candle_count") or 7),
            min_strength=float(settings.get("min_strength") or 15),
            quality_gate=float(settings.get("quality_gate") or 30),
            validity_seconds=int(settings.get("validity_seconds") or 60),
        )

    def _startup_scan(self) -> None:
        self._settings = load_settings()
        self._refresh_header()
        self._update_zone_status()
        region = self._settings.get("region")
        if not region:
            self.scan_demo(manual=False)
            self.toast_message("Calibra la zona para leer tu gráfico", 3200)
            return
        if self._startup_live:
            self._live = True
            self._sync_live_button()
            self._live_timer.start(max(3, int(self._settings.get("scan_interval") or 8)) * 1000)
        self._scan_live(manual=False)

    def _on_scan(self) -> None:
        if self._busy:
            return
        self._settings = load_settings()
        if not self._settings.get("region"):
            self.toast_message("Primero calibra la zona del gráfico", 2800)
            QTimer.singleShot(120, lambda: self.calibrate(after_live=False))
            return
        self._scan_live(manual=True)

    def _grab_with_avoid(self, region: Dict[str, Any]):
        overlap = False
        if self.isVisible():
            widget_rect = physical_rect_for_widget(self)
            left = max(int(widget_rect["left"]), int(region["left"]))
            top = max(int(widget_rect["top"]), int(region["top"]))
            right = min(
                int(widget_rect["left"]) + int(widget_rect["width"]),
                int(region["left"]) + int(region["width"]),
            )
            bottom = min(
                int(widget_rect["top"]) + int(widget_rect["height"]),
                int(region["top"]) + int(region["height"]),
            )
            overlap = right > left and bottom > top
        was_visible = self.isVisible()
        try:
            if overlap and was_visible:
                self.hide()
                QApplication.processEvents()
                time.sleep(0.15)
            return grab_region(region)
        finally:
            if overlap and was_visible:
                self.show()
                self.raise_()

    def _scan_live(self, *, manual: bool) -> None:
        if self._busy:
            return
        self._busy = True
        if manual:
            self._set_scan_busy(True, manual=True)
        try:
            self._settings = load_settings()
            self._refresh_header()
            self._update_zone_status()
            region = self._settings.get("region")
            if not region:
                if self._live:
                    self.set_live(False)
                if manual:
                    self.toast_message("Primero calibra la zona del gráfico", 2800)
                return
            frame = self._grab_with_avoid(region)
            result = self._analyze(frame, "live", self._settings)
            if result.get("ok"):
                self._store_result(result, live=True)
                self._apply_result(result, manual=manual)
            else:
                self._live_failures += 1
                error = str(result.get("error") or "No pude leer el gráfico.")
                hint = str(result.get("hint") or "")
                if manual or self._last_result is None:
                    self._show_error(error, hint, source="live", manual=manual)
                else:
                    self.toast_message(error, 3200)
                if self._live_failures >= 3:
                    self.set_live(False)
                    self.toast_message("En vivo detenido: revisa la zona o el zoom", 3600)
        except Exception as exc:  # captura o vision pueden fallar
            self._live_failures += 1
            message = f"No pude capturar la zona: {exc}"
            if manual or self._last_result is None:
                self._show_error(message, "Vuelve a calibrar la zona.", source="live", manual=manual)
            else:
                self.toast_message(message, 3200)
            if self._live_failures >= 3:
                self.set_live(False)
        finally:
            self._busy = False
            if manual:
                self._set_scan_busy(False, manual=True)

    def scan_demo(self, *, manual: bool = False) -> None:
        if self._busy:
            return
        self._busy = True
        try:
            if not DEMO_CHART.exists():
                ASSETS_DIR.mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(DEMO_CHART), demo_chart())
            frame = load_image_file(DEMO_CHART)
            if frame is None:
                self._show_error("No pude cargar el gráfico DEMO.", source="demo", manual=manual)
                return
            settings = dict(self._settings)
            result = analyze_image(
                frame,
                source="demo",
                asset="DEMO / EUR-USD OTC",
                broker="Gráfico sintético",
                timeframe=60,
                candle_count=int(settings.get("candle_count") or 7),
                min_strength=15,
                quality_gate=20,
                validity_seconds=60,
            )
            self._can_judge = False
            self._last_signal_id = None
            self._marked = None
            if result.get("ok"):
                self._apply_result(result, manual=False)
            else:
                self._show_error(
                    str(result.get("error") or "No pude leer el gráfico DEMO."),
                    str(result.get("hint") or ""),
                    source="demo",
                    manual=False,
                )
            if manual:
                self.toast_message("Gráfico DEMO · lectura sintética", 2400)
        finally:
            self._busy = False
            self._set_scan_busy(False, manual=True)

    def choose_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Elegir captura del gráfico",
            str(Path.home() / "Pictures"),
            "Imágenes (*.png *.jpg *.jpeg *.bmp *.webp);;Todos los archivos (*.*)",
        )
        if path:
            self.upload_image(path, manual=True)

    def upload_image(self, path: str, *, manual: bool = True) -> None:
        frame = load_image_file(path)
        if frame is None:
            self.toast_message("No pude leer esa imagen. Usa PNG o JPG.", 3000)
            return
        self.upload_frame(frame, manual=manual)

    def upload_frame(self, frame, *, manual: bool = True) -> None:
        if self._busy:
            return
        self._busy = True
        if manual:
            self._set_scan_busy(True, manual=True)
        try:
            self._settings = load_settings()
            self._refresh_header()
            result = self._analyze(frame, "upload", self._settings)
            if result.get("ok"):
                self._store_result(result, live=False)
                self._apply_result(result, manual=manual)
                if manual:
                    self.toast_message("Imagen analizada", 2200)
            else:
                self._show_error(
                    str(result.get("error") or "No pude leer la imagen."),
                    str(result.get("hint") or ""),
                    source="upload",
                    manual=manual,
                )
        finally:
            self._busy = False
            if manual:
                self._set_scan_busy(False, manual=True)

    def paste_clipboard(self) -> None:
        if self._busy:
            return
        clipboard = QGuiApplication.clipboard()
        image = clipboard.image()
        frame = qimage_to_bgr(image)
        if frame is not None:
            self.upload_frame(frame, manual=True)
            return
        mime = clipboard.mimeData()
        if mime is not None and mime.hasUrls():
            for url in mime.urls():
                path = url.toLocalFile()
                if path and Path(path).suffix.lower() in IMAGE_SUFFIXES:
                    self.upload_image(path, manual=True)
                    return
        self.toast_message("El portapapeles no contiene una imagen", 2800)

    def _maybe_alert(self, result: Dict[str, Any], *, manual: bool) -> None:
        if not self._settings.get("audio", True):
            return
        if result.get("source") == "demo":
            return
        direction = (result.get("signal") or {}).get("direction")
        if direction not in ("CALL", "PUT"):
            return
        if not manual and direction == self._last_alert_direction:
            return
        self._last_alert_direction = direction
        threading.Thread(target=_play_alert, args=(direction,), daemon=True).start()

    # ------------------------------------------------------------- live mode
    def _on_live_toggled(self, checked: bool) -> None:
        if checked and not self._settings.get("region"):
            self._sync_live_button()
            self.toast_message("Calibra la zona para activar EN VIVO", 2800)
            QTimer.singleShot(120, lambda: self.calibrate(after_live=True))
            return
        self.set_live(checked, user=True)

    def set_live(self, value: bool, *, user: bool = False) -> None:
        value = bool(value)
        if value and not self._settings.get("region"):
            if user:
                self.toast_message("Primero calibra la zona del gráfico", 2800)
            self._live = False
            self._sync_live_button()
            return
        changed = value != self._live
        self._live = value
        if value:
            interval = max(3, int(self._settings.get("scan_interval") or 8))
            self._live_timer.start(interval * 1000)
            QTimer.singleShot(80, lambda: self._scan_live(manual=False))
        else:
            self._live_timer.stop()
        self._sync_live_button()
        if changed:
            self.liveChanged.emit(value)
            self._save_state_soon()

    def _sync_live_button(self) -> None:
        self.btn_live.blockSignals(True)
        self.btn_live.setChecked(bool(self._live))
        self.btn_live.blockSignals(False)
        self.btn_live.setText("● EN VIVO" if self._live else "EN VIVO")
        self.btn_live.setProperty("live", bool(self._live))
        style = self.btn_live.style()
        style.unpolish(self.btn_live)
        style.polish(self.btn_live)
        self.mini_live.setVisible(bool(self._live))

    # ------------------------------------------------------------ calibration
    def calibrate(self, *, after_live: bool = False) -> None:
        if self._selector is not None:
            self._selector.raise_()
            return
        was_live = self._live
        self._live_timer.stop()
        if self.isVisible():
            self.hide()
        QApplication.processEvents()
        selector = RegionSelector()
        self._selector = selector

        def on_selected(region: Dict[str, int]) -> None:
            save_settings({"region": region})
            self._settings = load_settings()
            self._update_zone_status()
            self._refresh_header()
            self._restore_after_calibration(was_live or after_live)
            self.toast_message("Zona calibrada: " + format_region(region), 3000)
            QTimer.singleShot(220, lambda: self._scan_live(manual=True))

        def on_cancelled() -> None:
            self._restore_after_calibration(was_live)
            self.toast_message("Calibración cancelada", 2400)

        selector.selected.connect(on_selected)
        selector.cancelled.connect(on_cancelled)
        selector.destroyed.connect(lambda: setattr(self, "_selector", None))
        QTimer.singleShot(0, selector.start)

    def _restore_after_calibration(self, resume_live: bool) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        if resume_live:
            self._live = True
            self._live_timer.start(max(3, int(self._settings.get("scan_interval") or 8)) * 1000)
        self._sync_live_button()

    # -------------------------------------------------------------- settings
    def open_settings(self) -> None:
        if self._settings_dialog is not None:
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return
        was_live = self._live
        self._live_timer.stop()
        dialog = SettingsDialog(self, self._settings)
        self._settings_dialog = dialog
        saved = {"value": False}

        def on_saved(settings: Dict[str, Any]) -> None:
            saved["value"] = True
            self._settings = dict(settings)
            self._update_zone_status()
            self._refresh_header()
            self._live_timer.setInterval(max(3, int(settings.get("scan_interval") or 8)) * 1000)
            if self._live and not settings.get("region"):
                self._live = False
            self.settingsChanged.emit(settings)
            self.toast_message("Ajustes guardados", 2200)

        dialog.saved.connect(on_saved)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
            self._settings_dialog = None
        if self._live and self._settings.get("region"):
            self._live_timer.start(max(3, int(self._settings.get("scan_interval") or 8)) * 1000)
            if saved["value"]:
                QTimer.singleShot(160, lambda: self._scan_live(manual=False))
        elif was_live and not self._settings.get("region"):
            self._live = False
            self._sync_live_button()
        self._sync_live_button()

    # ---------------------------------------------------------------- preview
    def show_preview(self) -> None:
        if not self._last_image:
            self.toast_message("No hay captura para mostrar", 2400)
            return
        if self._preview is not None:
            self._preview.close()
            self._preview = None
        from .preview import PreviewWindow

        source = source_label(self._last_source)
        preview = PreviewWindow(self._last_image, f"{source} · última captura analizada", self)
        self._preview = preview
        preview.destroyed.connect(lambda: setattr(self, "_preview", None))
        preview.show()
        preview.raise_()
        preview.activateWindow()

    # -------------------------------------------------------------- messages
    def toast_message(self, text: str, duration: int = 2400) -> None:
        if not text:
            return
        self.toast.setText(text)
        self.toast.setFont(theme.font(8, "ui", QFont.Weight.Bold))
        self.toast.setMinimumWidth(0)
        self.toast.setMaximumWidth(16777215)
        self.toast.setWordWrap(False)
        self.toast.adjustSize()
        if self.toast.width() > self.card.width() - 24:
            self.toast.setFixedWidth(max(60, self.card.width() - 24))
            self.toast.adjustSize()
        self._place_toast()
        self.toast.show()
        self.toast.raise_()
        self._toast_timer.start(duration)

    def _place_toast(self) -> None:
        if not hasattr(self, "toast") or self.toast is None:
            return
        self.toast.adjustSize()
        x = max(8, (self.card.width() - self.toast.width()) // 2)
        y = max(8, self.card.height() - self.toast.height() - 10)
        self.toast.move(x, y)

    # -------------------------------------------------------------- dragging
    def dragEnterEvent(self, event) -> None:  # noqa: N802
        mime = event.mimeData()
        if mime.hasImage() or any(
            url.toLocalFile() and Path(url.toLocalFile()).suffix.lower() in IMAGE_SUFFIXES
            for url in (mime.urls() if mime.hasUrls() else [])
        ):
            event.acceptProposedAction()
            self.card.dragover = True
            self.card.update()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self.card.dragover = False
        self.card.update()

    def dropEvent(self, event) -> None:  # noqa: N802
        self.card.dragover = False
        self.card.update()
        mime = event.mimeData()
        if mime.hasUrls():
            for url in mime.urls():
                path = url.toLocalFile()
                if path and Path(path).suffix.lower() in IMAGE_SUFFIXES:
                    self.upload_image(path, manual=True)
                    event.acceptProposedAction()
                    return
        if mime.hasImage():
            image = mime.imageData()
            from PySide6.QtGui import QImage

            if isinstance(image, QImage):
                frame = qimage_to_bgr(image)
                if frame is not None:
                    self.upload_frame(frame, manual=True)
                    event.acceptProposedAction()
                    return
        self.toast_message("Arrastra una imagen PNG o JPG", 2600)

    # ----------------------------------------------------------- context menu
    def _request_hide(self) -> None:
        if self._close_to_tray:
            self.hideRequested.emit()
        else:
            self.quitRequested.emit()

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        menu = QMenu(self)
        action_scan = menu.addAction("Escanear ahora")
        action_scan.triggered.connect(lambda: self._on_scan())
        action_zone = menu.addAction("Calibrar zona")
        action_zone.triggered.connect(lambda: self.calibrate())
        action_image = menu.addAction("Subir imagen...")
        action_image.triggered.connect(lambda: self.choose_image())
        action_preview = menu.addAction("Ver última captura")
        action_preview.setEnabled(bool(self._last_image))
        action_preview.triggered.connect(lambda: self.show_preview())
        menu.addSeparator()
        action_mini = menu.addAction("Modo mini")
        action_mini.setCheckable(True)
        action_mini.setChecked(self._mini)
        action_mini.triggered.connect(self.set_mini)
        action_settings = menu.addAction("Ajustes...")
        action_settings.triggered.connect(lambda: self.open_settings())
        menu.addSeparator()
        action_hide = menu.addAction("Ocultar en bandeja" if self._close_to_tray else "Cerrar")
        action_hide.triggered.connect(lambda: self._request_hide())
        action_quit = menu.addAction("Salir")
        action_quit.triggered.connect(lambda: self.quitRequested.emit())
        menu.exec(event.globalPos())

    # ------------------------------------------------------------------ misc
    def set_close_to_tray(self, enabled: bool) -> None:
        self._close_to_tray = bool(enabled)
        self.btn_close.setToolTip("Ocultar en la bandeja" if enabled else "Cerrar")

    def set_hotkey_hint(self, hint: str) -> None:
        self._hotkey_hint = hint or ""
        suffix = f" ({hint})" if hint else ""
        self.btn_scan.setToolTip("Escanear la zona del gráfico ahora" + suffix)
        self.mini_scan.setToolTip("Escanear ahora" + suffix)

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def show_and_scan(self) -> None:
        if not self.isVisible():
            self.show()
        self.raise_()
        self.activateWindow()
        QTimer.singleShot(80, self._on_scan)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_state_now()
        if self._close_to_tray:
            event.ignore()
            self.hide()
            self.hideRequested.emit()
            return
        self._live_timer.stop()
        self._countdown_timer.stop()
        super().closeEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        self._save_state_now()
        super().hideEvent(event)
