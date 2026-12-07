"""PINKU OCR - API local (FastAPI).

Solo analisis visual en modo demo. Este servidor no tiene endpoints de compra,
venta ni conexion con ningun broker.
"""

from __future__ import annotations

import json
import platform
import subprocess
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional

import cv2
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from core import __version__
from core.capture import grab_region
from core.config import (
    APP_NAME,
    BASE_DIR,
    DEMO_CHART,
    DEMO_ONLY,
    VERSION,
    WEB_DIR,
    load_settings,
    save_settings,
)
from core.detector import decode_image
from core.engine import analyze_image
from core.journal import init_db, list_signals, record_signal, set_result, stats
from core.synthetic import demo_chart

MAX_UPLOAD = 12 * 1024 * 1024  # 12 MB
PORT = 8090

_last_live = {"ts": 0.0, "direction": None}


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if not DEMO_CHART.exists():
        cv2.imwrite(str(DEMO_CHART), demo_chart())
    yield


app = FastAPI(title=APP_NAME, version=VERSION, lifespan=lifespan, docs_url="/api/docs", redoc_url=None)


@app.exception_handler(HTTPException)
async def _http_error(_: Request, exc: HTTPException):
    detail = exc.detail
    if isinstance(detail, dict):
        payload = {"ok": False, **detail}
    else:
        payload = {"ok": False, "error": str(detail)}
    return JSONResponse(status_code=exc.status_code, content=payload)


def _settings_payload(settings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    settings = settings or load_settings()
    return {
        "settings": settings,
        "demo_only": DEMO_ONLY,
        "version": __version__,
        "platform": platform.system(),
        "region_ready": bool(settings.get("region")),
    }


def _analyze(img, *, source: str, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    settings = load_settings()
    if overrides:
        settings.update({k: v for k, v in overrides.items() if v is not None})
    return analyze_image(
        img,
        source=source,
        asset=settings["asset"],
        broker=settings["broker"],
        timeframe=int(settings["timeframe"]),
        candle_count=int(settings["candle_count"]),
        min_strength=float(settings["min_strength"]),
        quality_gate=float(settings["quality_gate"]),
        validity_seconds=int(settings["validity_seconds"]),
    )


def _store(result: Dict[str, Any], *, live: bool) -> None:
    if not result.get("ok"):
        return
    direction = result["signal"]["direction"]
    now = time.time()
    if live:
        # Evita llenar el historial con el mismo escaneo cada 8 segundos.
        if direction == _last_live["direction"] and now - _last_live["ts"] < 45:
            return
        _last_live["ts"] = now
        _last_live["direction"] = direction
    record_signal(result)


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health():
    settings = load_settings()
    return {
        "ok": True,
        "app": APP_NAME,
        "version": __version__,
        "demo_only": DEMO_ONLY,
        "region_ready": bool(settings.get("region")),
        "platform": platform.system(),
        "python": platform.python_version(),
        "time": int(time.time() * 1000),
    }


@app.get("/api/settings")
def get_settings():
    return {"ok": True, **_settings_payload()}


@app.post("/api/settings")
async def update_settings(request: Request):
    try:
        incoming = await request.json()
    except json.JSONDecodeError:
        raise HTTPException(400, "JSON invalido.")
    if not isinstance(incoming, dict):
        raise HTTPException(400, "Se esperaba un objeto de configuracion.")
    settings = save_settings(incoming)
    return {"ok": True, **_settings_payload(settings)}


@app.post("/api/region/select")
def select_region():
    """Abre un overlay sobre la pantalla del PC para dibujar la zona del grafico."""
    if platform.system() != "Windows":
        raise HTTPException(400, "La calibracion interactiva esta pensada para Windows.")
    script = BASE_DIR / "core" / "region_select.py"
    if not script.exists():
        raise HTTPException(500, "No encuentro core/region_select.py")
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "core.region_select"],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(408, "La seleccion tardo demasiado. Intenta de nuevo.")

    if proc.returncode != 0:
        message = (proc.stderr or "").strip().splitlines()
        reason = message[-1] if message else "Seleccion cancelada."
        raise HTTPException(400, f"Calibracion cancelada: {reason}")

    lines = [line for line in (proc.stdout or "").strip().splitlines() if line.strip()]
    if not lines:
        raise HTTPException(500, "No recibi la region seleccionada.")
    try:
        region = json.loads(lines[-1])
        region = {
            "left": int(region["left"]),
            "top": int(region["top"]),
            "width": int(region["width"]),
            "height": int(region["height"]),
        }
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        raise HTTPException(500, "La region seleccionada no es valida.")

    settings = save_settings({"region": region})
    return {"ok": True, "region": region, **_settings_payload(settings)}


@app.post("/api/scan/live")
def scan_live():
    settings = load_settings()
    region = settings.get("region")
    if not region:
        raise HTTPException(400, {"code": "NO_REGION", "error": "Primero calibra la zona del grafico."})
    try:
        img = grab_region(region)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(400, {"code": "CAPTURE_FAILED", "error": str(exc)})

    result = _analyze(img, source="live")
    _store(result, live=True)
    return {**result, "ok": result.get("ok", False)}


@app.post("/api/scan/upload")
async def scan_upload(
    file: UploadFile = File(...),
    asset: Optional[str] = Form(None),
    timeframe: Optional[int] = Form(None),
    candle_count: Optional[int] = Form(None),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "El archivo esta vacio.")
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "La imagen supera los 12 MB.")
    img = decode_image(raw)
    if img is None:
        raise HTTPException(400, "No pude leer la imagen. Usa PNG o JPG.")

    overrides = {}
    if asset:
        overrides["asset"] = asset[:48]
    if timeframe:
        overrides["timeframe"] = int(timeframe)
    if candle_count:
        overrides["candle_count"] = int(candle_count)
    if overrides:
        save_settings(overrides)

    result = _analyze(img, source="upload", overrides=overrides)
    _store(result, live=False)
    return {**result, "ok": result.get("ok", False)}


@app.post("/api/scan/demo")
def scan_demo(candle_count: int = Query(7, ge=5, le=10)):
    if not DEMO_CHART.exists():
        cv2.imwrite(str(DEMO_CHART), demo_chart())
    img = cv2.imread(str(DEMO_CHART), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(500, "No pude cargar el grafico de demostracion.")
    result = analyze_image(
        img,
        source="demo",
        asset="DEMO / EUR-USD OTC",
        broker="Grafico sintetico",
        timeframe=60,
        candle_count=candle_count,
        min_strength=15,
        quality_gate=20,
        validity_seconds=60,
    )
    return {**result, "ok": result.get("ok", False)}


@app.get("/api/journal")
def journal(limit: int = Query(30, ge=1, le=200)):
    return {"ok": True, "signals": list_signals(limit), "stats": stats()}


@app.post("/api/journal/result")
async def journal_result(request: Request):
    try:
        body = await request.json()
    except json.JSONDecodeError:
        raise HTTPException(400, "JSON invalido.")
    signal_id = str(body.get("id") or "").strip()
    result = body.get("result")
    if not signal_id:
        raise HTTPException(400, "Falta el id de la senal.")
    if result not in ("win", "loss", None):
        raise HTTPException(400, "Resultado invalido.")
    if not set_result(signal_id, result):
        raise HTTPException(404, "No encontre esa senal.")
    return {"ok": True, "stats": stats()}


@app.get("/api/stats")
def get_stats():
    return {"ok": True, "stats": stats()}


app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="info")


if __name__ == "__main__":
    main()
