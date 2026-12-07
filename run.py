"""Arranque de PINKU OCR (servidor local + navegador)."""

from __future__ import annotations

import argparse
import sys
import threading
import time
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from core.winutil import set_dpi_aware  # noqa: E402

set_dpi_aware()


def _open_browser(url: str, delay: float = 1.6) -> None:
    def worker() -> None:
        time.sleep(delay)
        try:
            webbrowser.open(url)
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True).start()


def main() -> int:
    parser = argparse.ArgumentParser(description="PINKU OCR - escaner de velas (solo demo)")
    parser.add_argument("--host", default="127.0.0.1", help="Interfaz de red (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8090, help="Puerto local (default 8090)")
    parser.add_argument("--no-browser", action="store_true", help="No abrir el navegador al iniciar")
    parser.add_argument(
        "--widget",
        action="store_true",
        help="Abrir el widget de escritorio (PySide6) en vez del panel web",
    )
    args = parser.parse_args()

    if args.widget:
        from overlay.app import main as widget_main

        return widget_main([])

    import uvicorn

    url = f"http://{'127.0.0.1' if args.host in ('0.0.0.0', '::') else args.host}:{args.port}"
    print("=" * 62)
    print("  PINKU OCR - escaner de velas  |  MODO DEMO, NO OPERA")
    print(f"  Panel: {url}")
    print("  Cierra esta ventana o pulsa Ctrl+C para detener.")
    print("=" * 62)

    if not args.no_browser:
        _open_browser(url)

    try:
        uvicorn.run("app:app", host=args.host, port=args.port, log_level="info")
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
