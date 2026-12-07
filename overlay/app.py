"""Arranque del widget PINKU OCR: bandeja, atajo global e instancia unica."""

from __future__ import annotations

import argparse
import ctypes
import sys
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import cv2
from PySide6.QtCore import QAbstractNativeEventFilter, QTimer
from PySide6.QtGui import QAction, QFont, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
)

from core.config import ASSETS_DIR, DATA_DIR, DEMO_CHART, WEB_DIR
from core.synthetic import demo_chart
from core.winutil import set_dpi_aware
from . import theme
from .widget import PinkuWidget

MUTEX_NAME = "Local\\PinkuOCRWidget_v1"
LOG_PATH = DATA_DIR / "widget.log"
HOTKEY_ID = 0xA17C
WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000

_MUTEX_HANDLE: Optional[int] = None


def _install_excepthook() -> None:
    def hook(exc_type, exc_value, exc_tb):  # noqa: ANN001
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            if LOG_PATH.exists() and LOG_PATH.stat().st_size > 256 * 1024:
                LOG_PATH.write_text("", encoding="utf-8")
            with LOG_PATH.open("a", encoding="utf-8") as handle:
                handle.write(f"\n[{datetime.now().isoformat(timespec='seconds')}]\n")
                handle.write(text)
        except OSError:
            pass
        try:
            QMessageBox.critical(
                None,
                "PINKU OCR · error",
                f"{exc_type.__name__}: {exc_value}\n\nDetalle en:\n{LOG_PATH}",
            )
        except Exception:
            pass

    sys.excepthook = hook


def _acquire_single_instance() -> bool:
    global _MUTEX_HANDLE
    if sys.platform != "win32":
        return True
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        if not handle:
            return True
        _MUTEX_HANDLE = handle
        return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS
    except OSError:
        return True


class GlobalHotkey(QAbstractNativeEventFilter):
    def __init__(self, callback) -> None:  # noqa: ANN001
        super().__init__()
        self.callback = callback
        self.registered = False
        self.hint = ""
        self._user32 = ctypes.windll.user32 if sys.platform == "win32" else None
        if self._user32 is None:
            return
        candidates = [
            (MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, "Ctrl+Alt+S"),
            (MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, "Ctrl+Shift+S"),
        ]
        for modifiers, hint in candidates:
            try:
                if self._user32.RegisterHotKey(None, HOTKEY_ID, modifiers, ord("S")):
                    self.registered = True
                    self.hint = hint
                    break
            except OSError:
                continue

    def nativeEventFilter(self, event_type, message):  # noqa: N802
        try:
            name = bytes(event_type)
        except (TypeError, ValueError):
            name = b""
        if name in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            try:
                import ctypes.wintypes as wintypes

                msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
                if msg.message == WM_HOTKEY and int(msg.wParam) == HOTKEY_ID:
                    self.callback()
                    return True
            except Exception:
                pass
        return False

    def unregister(self) -> None:
        if self._user32 is not None and self.registered:
            try:
                self._user32.UnregisterHotKey(None, HOTKEY_ID)
            except OSError:
                pass
            self.registered = False

    def scan_text(self) -> str:
        return f"Escanear ahora    {self.hint}" if self.registered else "Escanear ahora"


def _ensure_demo_chart() -> None:
    if not DEMO_CHART.exists():
        ASSETS_DIR.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(DEMO_CHART), demo_chart())


def _make_tray(app: QApplication, widget: PinkuWidget, icon: QIcon) -> QSystemTrayIcon | None:
    if not QSystemTrayIcon.isSystemTrayAvailable():
        widget.set_close_to_tray(False)
        return None
    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("PINKU OCR · solo demo")
    menu = QMenu()
    # Conserva una referencia Python: el menu debe vivir tanto como la bandeja.
    tray._pinku_menu = menu  # type: ignore[attr-defined]
    action_show = menu.addAction("Mostrar / ocultar")
    action_show.triggered.connect(lambda: widget.toggle_visibility())
    action_scan = menu.addAction("Escanear ahora")
    action_scan.triggered.connect(lambda: widget.show_and_scan())
    action_zone = menu.addAction("Calibrar zona")
    action_zone.triggered.connect(lambda: widget.calibrate())
    action_image = menu.addAction("Subir imagen...")
    action_image.triggered.connect(lambda: widget.choose_image())
    action_settings = menu.addAction("Ajustes...")
    action_settings.triggered.connect(lambda: widget.open_settings())
    menu.addSeparator()
    action_live = menu.addAction("En vivo")
    action_live.setCheckable(True)
    action_live.setChecked(widget.is_live())

    def on_tray_live(checked: bool) -> None:
        widget.request_live(checked)
        QTimer.singleShot(0, lambda: _sync_check(action_live, widget.is_live()))

    action_live.toggled.connect(on_tray_live)
    action_mini = menu.addAction("Modo mini")
    action_mini.setCheckable(True)
    action_mini.setChecked(widget.is_mini())
    action_mini.toggled.connect(widget.set_mini)
    menu.addSeparator()

    action_quit = menu.addAction("Salir")
    action_quit.triggered.connect(lambda: widget.quitRequested.emit())
    tray.setContextMenu(menu)

    widget.liveChanged.connect(lambda value: _sync_check(action_live, value))
    widget.miniChanged.connect(lambda value: _sync_check(action_mini, value))

    last_notified = {"direction": None}

    def sync_tooltip(payload: dict[str, Any]) -> None:
        if not payload.get("ok"):
            tray.setToolTip("PINKU OCR · sin lectura")
            return
        signal = payload.get("signal") or {}
        direction = signal.get("direction") or "ESPERAR"
        pct = signal.get("call_pct") if direction == "CALL" else signal.get("put_pct")
        quality = signal.get("quality") or ""
        try:
            label = f"{direction} {float(pct):.0f}%"
        except (TypeError, ValueError):
            label = direction
        tray.setToolTip(f"PINKU OCR · {label} · calidad {quality}")
        if (
            not widget.isVisible()
            and direction in ("CALL", "PUT")
            and quality in ("ALTA", "MEDIA")
            and last_notified["direction"] != direction
            and tray.supportsMessages()
        ):
            last_notified["direction"] = direction
            tray.showMessage(
                "PINKU OCR · DEMO",
                f"{label} · calidad {quality}",
                QSystemTrayIcon.MessageIcon.Information,
                3200,
            )

    widget.signalChanged.connect(sync_tooltip)

    hint_shown = {"value": False}

    def on_hide_requested() -> None:
        widget.hide()
        if not hint_shown["value"] and tray.supportsMessages():
            hint_shown["value"] = True
            tray.showMessage(
                "PINKU OCR sigue activo",
                "El widget quedó en la bandeja. Clic para mostrarlo, clic derecho para salir.",
                QSystemTrayIcon.MessageIcon.Information,
                3500,
            )

    widget.hideRequested.connect(on_hide_requested)

    def on_activated(reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            widget.toggle_visibility()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            widget.show()
            widget.raise_()
            widget.activateWindow()

    tray.activated.connect(on_activated)
    widget.set_close_to_tray(True)
    tray.show()
    return tray


def _sync_check(action: QAction, value: bool) -> None:
    action.blockSignals(True)
    action.setChecked(bool(value))
    action.blockSignals(False)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="pinku-widget", description="Widget PINKU OCR (solo demo)")
    parser.add_argument("--smoke", action="store_true", help="Mostrar, capturar y salir (pruebas)")
    parser.add_argument("--shot", default="", help="Ruta del PNG para --smoke")
    args = parser.parse_args(argv)

    _install_excepthook()
    set_dpi_aware()

    app = QApplication(sys.argv[:1])
    app.setApplicationName("PINKU OCR")
    app.setApplicationDisplayName("PINKU OCR")
    app.setOrganizationName("Pinku")
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setFont(theme.font(10, "ui", QFont.Weight.Normal))
    app.setStyleSheet(theme.build_qss())

    if not args.smoke and not _acquire_single_instance():
        QMessageBox.information(
            None,
            "PINKU OCR ya está abierto",
            "El widget ya se está ejecutando.\nBúscalo en la bandeja del sistema.",
        )
        return 0

    _ensure_demo_chart()
    icon = QIcon(str(WEB_DIR / "icon.svg"))
    if icon.isNull():
        icon = app.style().standardIcon(app.style().StandardPixmap.SP_ComputerIcon)
    app.setWindowIcon(icon)

    widget = PinkuWidget(icon=icon, startup=True, persist=not args.smoke)
    widget.show()
    widget.raise_()

    tray = None
    hotkey = GlobalHotkey(widget.show_and_scan)
    if not args.smoke:
        tray = _make_tray(app, widget, icon)
        if hotkey.registered:
            app.installNativeEventFilter(hotkey)
            widget.set_hotkey_hint(hotkey.hint)
            if tray is not None:
                # Refresca el texto del menu de la bandeja con el atajo real.
                for action in tray.contextMenu().actions():
                    if action.text().startswith("Escanear ahora"):
                        action.setText(hotkey.scan_text())
                        break
        app.aboutToQuit.connect(hotkey.unregister)

    def shutdown() -> None:
        widget.persist_state()
        hotkey.unregister()
        if tray is not None:
            tray.hide()
        app.quit()

    widget.quitRequested.connect(shutdown)

    if args.smoke:
        target = Path(args.shot) if args.shot else DATA_DIR / "widget_smoke.png"
        target.parent.mkdir(parents=True, exist_ok=True)

        def snap() -> None:
            try:
                widget.grab().save(str(target), "PNG")
                print(f"SMOKE {target} {widget.width()}x{widget.height()}")
            finally:
                app.quit()

        QTimer.singleShot(1700, snap)

    exit_code = app.exec()
    if tray is not None:
        tray.hide()
    return int(exit_code)


if __name__ == "__main__":
    raise SystemExit(main())
