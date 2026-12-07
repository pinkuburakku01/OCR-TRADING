"""Tema visual PINKU OCR (rosa / oro / negro estilo HUD RPG)."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtGui import QColor, QFont, QFontDatabase

# Paleta compartida con el panel web.
BG_DARK = "#08060f"
BG_DEEP = "#0b0814"
BG_CARD = "#120e1c"
BG_FRAME = "#130f1e"
BG_SOFT = "#1a1426"
GOLD = "#c59b27"
GOLD_BRIGHT = "#f1c40f"
PINK = "#ff2a85"
PINK_SOFT = "#f770a3"
GREEN = "#82ff7d"
GREEN_DEEP = "#2ecc71"
RED = "#ff4d6d"
CYAN = "#00d2d3"
PURPLE = "#9b59b6"
TEXT = "#ecebf2"
MUTED = "#8b859e"
LINE = "#352c49"

CALL_COLOR = GREEN
PUT_COLOR = PINK
WAIT_COLOR = GOLD_BRIGHT
ERROR_COLOR = RED


def qcolor(value: str, alpha: int = 255) -> QColor:
    color = QColor(value)
    color.setAlpha(alpha)
    return color


def direction_color(direction: str) -> str:
    return {
        "CALL": CALL_COLOR,
        "PUT": PUT_COLOR,
        "ESPERAR": WAIT_COLOR,
        "SIN LECTURA": ERROR_COLOR,
    }.get(direction or "", MUTED)


@lru_cache(maxsize=None)
def family(kind: str = "ui") -> str:
    available = set(QFontDatabase.families())
    candidates = {
        "display": ["Cinzel", "Palatino Linotype", "Georgia", "Times New Roman", "Segoe UI"],
        "ui": ["Rajdhani", "Segoe UI", "Tahoma", "Arial"],
        "mono": ["Fira Code", "Consolas", "Cascadia Mono", "Courier New"],
    }.get(kind, ["Segoe UI"])
    for name in candidates:
        if name in available:
            return name
    return candidates[-1]


def font(size: float, kind: str = "ui", weight: QFont.Weight = QFont.Weight.Normal,
         *, spacing: float = 0.0, italic: bool = False) -> QFont:
    qfont = QFont(family(kind))
    qfont.setPixelSize(max(6, int(round(size))))
    qfont.setWeight(weight)
    qfont.setItalic(italic)
    if spacing:
        qfont.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return qfont


def build_qss() -> str:
    """Construye la hoja de estilos cuando ya existe QApplication."""
    return f"""
QWidget {{
    color: {TEXT};
    font-family: "{family('ui')}";
    font-size: 10px;
    background: transparent;
}}
QToolTip {{
    background: {BG_FRAME};
    color: {TEXT};
    border: 1px solid {GOLD};
    border-radius: 5px;
    padding: 5px 7px;
    font-size: 10px;
}}
QLabel#Title {{
    color: {GOLD_BRIGHT};
    font-size: 13px;
    font-weight: 800;
}}
QLabel#Subtitle {{
    color: {MUTED};
    font-size: 8px;
    font-weight: 600;
}}
QLabel#SectionLabel {{
    color: {MUTED};
    font-size: 8px;
    font-weight: 700;
}}
QLabel#Note {{
    color: {MUTED};
    font-size: 8px;
}}
QLabel#Countdown {{
    color: {TEXT};
    font-size: 9px;
    font-weight: 600;
}}
QLabel#JournalStats {{
    color: {MUTED};
    font-size: 8px;
    font-weight: 600;
}}
QLabel#Footer {{
    color: #6d6780;
    font-size: 7px;
    font-weight: 700;
}}
QLabel#FieldLabel {{
    color: {MUTED};
    font-size: 8px;
    font-weight: 700;
}}
QLabel#Hint {{
    color: #6d6780;
    font-size: 8px;
}}
QLabel#Toast {{
    background: #1a0f1f;
    color: {GOLD_BRIGHT};
    border: 1px solid {GOLD};
    border-radius: 6px;
    padding: 4px 9px;
    font-size: 8px;
    font-weight: 700;
}}
QFrame#Panel {{
    background: rgba(255, 255, 255, 0.018);
    border: 1px solid rgba(197, 155, 39, 0.16);
    border-radius: 10px;
}}
QFrame#StatBox {{
    background: rgba(255, 255, 255, 0.012);
    border: 1px solid rgba(53, 44, 73, 0.55);
    border-radius: 7px;
}}
QLabel#StatTitle {{
    color: {MUTED};
    font-size: 7px;
    font-weight: 700;
}}
QLabel#StatValue {{
    color: {TEXT};
    font-size: 12px;
    font-weight: 800;
}}
QLabel#Source {{
    font-size: 7px;
    font-weight: 800;
    padding: 2px 6px;
    border-radius: 5px;
    border: 1px solid {LINE};
    color: {MUTED};
}}
QLabel#Source[source="demo"] {{
    color: {GOLD_BRIGHT};
    border-color: rgba(197, 155, 39, 0.6);
    background: rgba(197, 155, 39, 0.10);
}}
QLabel#Source[source="live"] {{
    color: {GREEN};
    border-color: rgba(130, 255, 125, 0.55);
    background: rgba(130, 255, 125, 0.08);
}}
QLabel#Source[source="upload"] {{
    color: {CYAN};
    border-color: rgba(0, 210, 211, 0.55);
    background: rgba(0, 210, 211, 0.08);
}}
QPushButton {{
    border-radius: 8px;
    font-size: 9px;
    font-weight: 800;
    padding: 0 9px;
}}
QPushButton:disabled {{
    color: #5d5770;
    border-color: #2a233b;
    background: rgba(255, 255, 255, 0.015);
}}
QPushButton#IconButton {{
    background: transparent;
    border: none;
    color: {MUTED};
    font-size: 14px;
    font-weight: 700;
    padding: 0;
    border-radius: 6px;
}}
QPushButton#IconButton:hover {{
    color: {GOLD_BRIGHT};
    background: rgba(197, 155, 39, 0.10);
}}
QPushButton#IconButton:pressed {{
    background: rgba(255, 42, 133, 0.14);
}}
QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {GOLD}, stop:0.55 {GOLD_BRIGHT}, stop:1 #d8a91c);
    color: #171005;
    border: 1px solid #ffd75a;
}}
QPushButton#Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #d9ab2f, stop:0.55 #ffe15a, stop:1 #edbc26);
}}
QPushButton#Primary:pressed {{
    background: #b8891d;
    border-color: #c59b27;
}}
QPushButton#Live {{
    background: rgba(255, 42, 133, 0.06);
    border: 1px solid rgba(255, 42, 133, 0.45);
    color: {PINK_SOFT};
}}
QPushButton#Live:hover {{
    background: rgba(255, 42, 133, 0.14);
    color: #ff9ac5;
}}
QPushButton#Live[live="true"] {{
    background: rgba(255, 42, 133, 0.20);
    border: 1px solid {PINK};
    color: #ffd7e7;
}}
QPushButton#Ghost {{
    background: rgba(255, 255, 255, 0.015);
    border: 1px solid rgba(197, 155, 39, 0.30);
    color: #cfc4a4;
}}
QPushButton#Ghost:hover {{
    background: rgba(197, 155, 39, 0.12);
    border-color: {GOLD};
    color: {GOLD_BRIGHT};
}}
QPushButton#Win {{
    background: rgba(130, 255, 125, 0.05);
    border: 1px solid rgba(130, 255, 125, 0.38);
    color: #b9f7b3;
}}
QPushButton#Win:hover, QPushButton#Win:checked {{
    background: rgba(130, 255, 125, 0.18);
    border-color: {GREEN};
    color: #e0ffdc;
}}
QPushButton#Loss {{
    background: rgba(255, 77, 109, 0.05);
    border: 1px solid rgba(255, 77, 109, 0.38);
    color: #ffb3c1;
}}
QPushButton#Loss:hover, QPushButton#Loss:checked {{
    background: rgba(255, 77, 109, 0.18);
    border-color: {RED};
    color: #ffdde4;
}}
QPushButton#Danger {{
    background: transparent;
    border: 1px solid rgba(255, 77, 109, 0.40);
    color: {RED};
}}
QPushButton#Danger:hover {{
    background: rgba(255, 77, 109, 0.12);
    border-color: {RED};
}}
QPushButton#Quiet {{
    background: transparent;
    border: 1px solid {LINE};
    color: {MUTED};
}}
QPushButton#Quiet:hover {{
    border-color: {GOLD};
    color: {GOLD_BRIGHT};
}}
QLineEdit, QSpinBox, QComboBox {{
    background: #0d0917;
    border: 1px solid {LINE};
    border-radius: 6px;
    padding: 3px 7px;
    color: {TEXT};
    selection-background-color: {PINK};
    selection-color: #ffffff;
    min-height: 22px;
    font-size: 10px;
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border-color: {GOLD};
}}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{
    color: #5d5770;
}}
QComboBox::drop-down {{
    border: none;
    width: 18px;
}}
QComboBox QAbstractItemView {{
    background: {BG_FRAME};
    border: 1px solid {GOLD};
    color: {TEXT};
    selection-background-color: {PINK};
    selection-color: #ffffff;
    outline: none;
    padding: 2px;
}}
QSpinBox::up-button, QSpinBox::down-button {{
    width: 14px;
    background: {BG_SOFT};
    border-left: 1px solid {LINE};
}}
QCheckBox {{
    color: {TEXT};
    font-size: 9px;
    spacing: 7px;
}}
QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {LINE};
    border-radius: 4px;
    background: #0d0917;
}}
QCheckBox::indicator:hover {{
    border-color: {GOLD};
}}
QCheckBox::indicator:checked {{
    background: {PINK};
    border-color: {GOLD_BRIGHT};
}}
QMenu {{
    background: {BG_FRAME};
    color: {TEXT};
    border: 1px solid {GOLD};
    border-radius: 6px;
    padding: 4px;
}}
QMenu::item {{
    padding: 5px 20px 5px 24px;
    border-radius: 4px;
    font-size: 10px;
}}
QMenu::item:selected {{
    background: rgba(255, 42, 133, 0.18);
    color: #ffffff;
}}
QMenu::separator {{
    height: 1px;
    background: {LINE};
    margin: 4px 8px;
}}
QMenu::indicator {{
    width: 10px;
    height: 10px;
    margin-left: 7px;
}}
"""
