"""Arranque directo del widget de escritorio (sin servidor web)."""

from __future__ import annotations

from overlay.app import main

if __name__ == "__main__":
    raise SystemExit(main())
