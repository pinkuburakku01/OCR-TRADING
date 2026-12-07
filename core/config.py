"""Configuracion local de PINKU OCR.

Todo vive en disco (data/settings.json + data/pinku_ocr.db). No hay nube
ni credenciales de broker: la app jamas envia ordenes.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
WEB_DIR = BASE_DIR / "web"
ASSETS_DIR = BASE_DIR / "assets"
SETTINGS_PATH = DATA_DIR / "settings.json"
DB_PATH = DATA_DIR / "pinku_ocr.db"
DEMO_CHART = ASSETS_DIR / "demo_iq_option.png"

DATA_DIR.mkdir(parents=True, exist_ok=True)
ASSETS_DIR.mkdir(parents=True, exist_ok=True)

# Modo demo duro: no existe ninguna ruta de ejecucion de ordenes.
DEMO_ONLY = True
APP_NAME = "PINKU OCR"
VERSION = "1.0.0"

DEFAULT_SETTINGS: Dict[str, Any] = {
    "region": None,               # {"left", "top", "width", "height"}
    "asset": "EUR/USD (OTC)",
    "broker": "IQ Option",
    "timeframe": 60,              # segundos por vela
    "candle_count": 7,            # 5..10 velas analizadas
    "scan_interval": 8,           # segundos entre escaneos en vivo
    "validity_seconds": 60,       # vigencia de la senal
    "min_strength": 15,           # % minimo de consenso para senalar
    "quality_gate": 30,           # calidad minima para mostrar CALL/PUT
    "audio": True,
}


def _merge(base: Dict[str, Any], incoming: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for key, value in (incoming or {}).items():
        if key in out:
            out[key] = value
    return out


def _sanitize(settings: Dict[str, Any]) -> Dict[str, Any]:
    s = _merge(DEFAULT_SETTINGS, settings)

    try:
        s["candle_count"] = max(5, min(10, int(s["candle_count"])))
    except (TypeError, ValueError):
        s["candle_count"] = 7
    try:
        s["timeframe"] = max(10, min(3600, int(s["timeframe"])))
    except (TypeError, ValueError):
        s["timeframe"] = 60
    try:
        s["scan_interval"] = max(3, min(120, int(s["scan_interval"])))
    except (TypeError, ValueError):
        s["scan_interval"] = 8
    try:
        s["validity_seconds"] = max(5, min(3600, int(s["validity_seconds"])))
    except (TypeError, ValueError):
        s["validity_seconds"] = 60
    # Una senal es para la siguiente vela: su vigencia no supera la temporalidad.
    s["validity_seconds"] = min(s["validity_seconds"], s["timeframe"])
    try:
        s["min_strength"] = max(0, min(100, float(s["min_strength"])))
    except (TypeError, ValueError):
        s["min_strength"] = 15
    try:
        s["quality_gate"] = max(0, min(100, float(s["quality_gate"])))
    except (TypeError, ValueError):
        s["quality_gate"] = 30

    region = s.get("region")
    if region:
        try:
            region = {
                "left": int(region["left"]),
                "top": int(region["top"]),
                "width": max(40, int(region["width"])),
                "height": max(40, int(region["height"])),
            }
            if region["width"] < 40 or region["height"] < 40:
                region = None
        except (KeyError, TypeError, ValueError):
            region = None
    else:
        region = None
    s["region"] = region

    s["asset"] = str(s.get("asset") or DEFAULT_SETTINGS["asset"])[:48]
    s["broker"] = str(s.get("broker") or DEFAULT_SETTINGS["broker"])[:32]
    s["audio"] = bool(s.get("audio"))
    return s


def load_settings() -> Dict[str, Any]:
    if SETTINGS_PATH.exists():
        try:
            raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            raw = {}
    else:
        raw = {}
    return _sanitize(raw)


def save_settings(incoming: Dict[str, Any]) -> Dict[str, Any]:
    settings = _sanitize(_merge(load_settings(), incoming or {}))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(DATA_DIR), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(settings, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, SETTINGS_PATH)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return settings
