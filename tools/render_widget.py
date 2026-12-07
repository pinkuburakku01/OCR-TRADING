"""Renderiza el widget y sus dialogos a PNG (offscreen) para revisar el diseno."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from PySide6.QtWidgets import QApplication  # noqa: E402

from core.journal import init_db  # noqa: E402
from overlay import theme  # noqa: E402
from overlay.settings_dialog import SettingsDialog  # noqa: E402
from overlay.widget import PinkuWidget  # noqa: E402


def main() -> int:
    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(theme.build_qss())
    init_db()

    out_dir = BASE / "data" / "shots"
    out_dir.mkdir(parents=True, exist_ok=True)

    widget = PinkuWidget(startup=False, persist=False)
    widget.show()
    widget.scan_demo(manual=False)
    app.processEvents()
    widget.grab().save(str(out_dir / "widget_full.png"), "PNG")
    print("full", widget.size().width(), widget.size().height())

    widget.set_mini(True)
    app.processEvents()
    widget.grab().save(str(out_dir / "widget_mini.png"), "PNG")
    print("mini", widget.size().width(), widget.size().height())

    widget.set_mini(False)
    dialog = SettingsDialog(widget, widget._settings)  # noqa: SLF001
    dialog.show()
    app.processEvents()
    dialog.grab().save(str(out_dir / "widget_settings.png"), "PNG")
    print("settings", dialog.size().width(), dialog.size().height())
    dialog.close()
    widget.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
