"""Registro local (SQLite) de senales y resultados manuales. Solo demo."""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS signals (
    id TEXT PRIMARY KEY,
    scanned_ms INTEGER NOT NULL,
    scanned_at TEXT NOT NULL,
    asset TEXT,
    broker TEXT,
    timeframe INTEGER,
    direction TEXT,
    strength REAL,
    confidence REAL,
    quality TEXT,
    quality_score REAL,
    call_pct REAL,
    put_pct REAL,
    source TEXT,
    strategies TEXT,
    result TEXT,
    result_ms INTEGER
);
CREATE INDEX IF NOT EXISTS idx_signals_ms ON signals (scanned_ms DESC);
"""


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    """Abre una conexion y la cierra siempre (Windows bloquea archivos abiertos)."""
    conn = sqlite3.connect(str(DB_PATH), timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(SCHEMA)


def _pct(value: Any) -> float:
    """Porcentaje del voto; 0 es valido (solo None cuenta como ausente)."""
    return 50.0 if value is None else float(value)


def record_signal(result: Dict[str, Any]) -> None:
    signal = result.get("signal") or {}
    meta = result.get("meta") or {}
    try:
        with _connect() as conn:
            conn.execute(
                """INSERT OR REPLACE INTO signals
                (id, scanned_ms, scanned_at, asset, broker, timeframe, direction,
                 strength, confidence, quality, quality_score, call_pct, put_pct,
                 source, strategies)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    result.get("id"),
                    int(result.get("scanned_ms") or time.time() * 1000),
                    result.get("scanned_at") or "",
                    meta.get("asset") or "",
                    meta.get("broker") or "",
                    int(meta.get("timeframe") or 60),
                    signal.get("direction") or "ESPERAR",
                    float(signal.get("strength") or 0),
                    float(signal.get("confidence") or 0),
                    signal.get("quality") or "",
                    float(signal.get("quality_score") or 0),
                    float(_pct(signal.get("call_pct"))),
                    float(_pct(signal.get("put_pct"))),
                    result.get("source") or "upload",
                    json.dumps(result.get("strategies") or [], ensure_ascii=False),
                ),
            )
            # conserva un historial razonable
            conn.execute(
                "DELETE FROM signals WHERE id NOT IN (SELECT id FROM signals ORDER BY scanned_ms DESC LIMIT 800)"
            )
    except sqlite3.Error:
        pass


def set_result(signal_id: str, result: Optional[str]) -> bool:
    if result not in ("win", "loss", None):
        return False
    try:
        with _connect() as conn:
            cur = conn.execute(
                "UPDATE signals SET result=?, result_ms=? WHERE id=?",
                (result, int(time.time() * 1000) if result else None, signal_id),
            )
            return cur.rowcount > 0
    except sqlite3.Error:
        return False


def list_signals(limit: int = 30) -> List[Dict[str, Any]]:
    limit = max(1, min(200, int(limit)))
    try:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT * FROM signals ORDER BY scanned_ms DESC LIMIT ?", (limit,)
            ).fetchall()
    except sqlite3.Error:
        return []
    out: List[Dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        try:
            item["strategies"] = json.loads(item.get("strategies") or "[]")
        except json.JSONDecodeError:
            item["strategies"] = []
        out.append(item)
    return out


def stats() -> Dict[str, Any]:
    empty = {"wins": 0, "losses": 0, "pending": 0, "total": 0, "winrate": 0.0,
             "calls": 0, "puts": 0, "last_ms": None}
    try:
        with _connect() as conn:
            row = conn.execute(
                """SELECT
                    SUM(CASE WHEN result='win' THEN 1 ELSE 0 END) AS wins,
                    SUM(CASE WHEN result='loss' THEN 1 ELSE 0 END) AS losses,
                    SUM(CASE WHEN result IS NULL AND direction != 'ESPERAR' THEN 1 ELSE 0 END) AS pending,
                    COUNT(*) AS total,
                    SUM(CASE WHEN direction='CALL' THEN 1 ELSE 0 END) AS calls,
                    SUM(CASE WHEN direction='PUT' THEN 1 ELSE 0 END) AS puts,
                    MAX(scanned_ms) AS last_ms
                FROM signals"""
            ).fetchone()
    except sqlite3.Error:
        return empty
    if not row:
        return empty
    wins = int(row["wins"] or 0)
    losses = int(row["losses"] or 0)
    decided = wins + losses
    return {
        "wins": wins,
        "losses": losses,
        "pending": int(row["pending"] or 0),
        "total": int(row["total"] or 0),
        "winrate": round(100.0 * wins / decided, 1) if decided else 0.0,
        "calls": int(row["calls"] or 0),
        "puts": int(row["puts"] or 0),
        "last_ms": int(row["last_ms"]) if row["last_ms"] else None,
    }
