#!/usr/bin/env python3
"""Recommend thesis-specific stops from recorded MAE/MFE data."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg

ROOT = Path(os.getenv("BTA_ROOT", "/Users/mimo13/bots-trading-autonomos-runtime"))
DB_URL = os.getenv("DATABASE_URL", "postgresql:///bots_dashboard")
OUT_DIR = ROOT / "runtime" / "validation"
OUT_FILE = OUT_DIR / "stop_recommendations.json"
CFG_PATH = ROOT / "orchestrator_config.json"


def sf(v: Any, d: float = 0.0) -> float:
    try:
        if v is None or v == "":
            return d
        return float(v)
    except Exception:
        return d


def percentile(vals: list[float], pct: float) -> float | None:
    if not vals:
        return None
    vals = sorted(vals)
    idx = min(len(vals) - 1, max(0, round((pct / 100.0) * (len(vals) - 1))))
    return vals[idx]


def main() -> None:
    items = []
    cfg = json.loads(CFG_PATH.read_text()) if CFG_PATH.exists() else {}
    active_bots = [b.get("name") for b in cfg.get("bots", []) if b.get("name")]
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        conn.execute((ROOT / "sql" / "schema.sql").read_text())
        bots = active_bots or [r[0] for r in conn.execute("select distinct bot_name from trades order by 1").fetchall()]
        for bot in bots:
            rows = conn.execute(
                """
                select result, mae_pct, mfe_pct, mae_atr, mfe_atr
                from trades
                where bot_name=%s and result in ('WIN','LOSS')
                """,
                [bot],
            ).fetchall()
            winner_mae_atr = [abs(sf(r[3])) for r in rows if r[0] == "WIN" and r[3] is not None]
            loser_mae_atr = [abs(sf(r[3])) for r in rows if r[0] == "LOSS" and r[3] is not None]
            winner_mae_pct = [abs(sf(r[1])) for r in rows if r[0] == "WIN" and r[1] is not None]
            rec_atr = percentile(winner_mae_atr, 85)
            rec_pct = percentile(winner_mae_pct, 85)
            items.append(
                {
                    "bot_name": bot,
                    "closed_trades": len(rows),
                    "mae_samples": len(winner_mae_atr) + len(loser_mae_atr),
                    "winner_mae_atr_p85": rec_atr,
                    "winner_mae_pct_p85": rec_pct,
                    "recommended_stop_atr": round((rec_atr or 1.0) * 1.15, 4) if rec_atr is not None else None,
                    "recommended_stop_pct": round((rec_pct or 0.0) * 1.15, 4) if rec_pct is not None else None,
                    "status": "DATA_READY" if rec_atr is not None or rec_pct is not None else "NEEDS_MAE_MFE_LOGGING",
                }
            )
    out = {"generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "items": items}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps({"ok": True, "path": str(OUT_FILE), "items": len(items)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
