"""Genera assets/demo_iq_option.png a partir del grafico sintetico."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import cv2  # noqa: E402

from core.config import DEMO_CHART  # noqa: E402
from core.synthetic import demo_chart  # noqa: E402


def main() -> int:
    img = demo_chart()
    DEMO_CHART.parent.mkdir(parents=True, exist_ok=True)
    ok = cv2.imwrite(str(DEMO_CHART), img)
    print(f"{'OK' if ok else 'ERROR'} -> {DEMO_CHART}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
