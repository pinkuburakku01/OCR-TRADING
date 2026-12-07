"""Utilidades de Windows (DPI). Permiten que Tk y mss usen los mismos pixeles."""

from __future__ import annotations

import sys


def set_dpi_aware() -> None:
    """Marca el proceso como DPI-aware para que la seleccion de region coincida
    con los pixeles reales que captura mss en pantallas con escalado."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        # Windows 10/11: per-monitor DPI awareness
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
