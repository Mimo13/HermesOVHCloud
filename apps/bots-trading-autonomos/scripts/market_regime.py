#!/usr/bin/env python3
"""Market regime snapshot for the paper bot fleet.

Outputs a deterministic JSON snapshot used by the orchestrator, dashboard and
trade labelling. It intentionally avoids LLM decisions.
"""
from __future__ import annotations

import csv
import json
import math
import os
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(os.getenv("BTA_ROOT", "/Users/mimo13/bots-trading-autonomos-runtime"))
CFG_PATH = ROOT / "orchestrator_config.json"
LIVE_DIR = ROOT / "runtime" / "live"
OUT_DIR = ROOT / "runtime" / "regime"
OUT_FILE = OUT_DIR / "market_regime.json"


def sf(v: Any, d: float = 0.0) -> float:
    try:
        if v is None or v == "":
            return d
        return float(v)
    except Exception:
        return d


def ema(values: list[float], period: int) -> float:
    if not values:
        return 0.0
    k = 2.0 / (period + 1.0)
    cur = values[0]
    for v in values[1:]:
        cur = v * k + cur * (1.0 - k)
    return cur


def read_ohlcv(symbol: str, timeframe: str, limit: int = 260) -> list[dict[str, float]]:
    path = LIVE_DIR / f"{symbol}_{timeframe}.csv"
    if not path.exists():
        return []
    rows: list[dict[str, float]] = []
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            vals = list(row.values())
            rows.append(
                {
                    "open": sf(row.get("open") or row.get("Open") or (vals[1] if len(vals) > 1 else 0)),
                    "high": sf(row.get("high") or row.get("High") or (vals[2] if len(vals) > 2 else 0)),
                    "low": sf(row.get("low") or row.get("Low") or (vals[3] if len(vals) > 3 else 0)),
                    "close": sf(row.get("close") or row.get("Close") or (vals[4] if len(vals) > 4 else 0)),
                    "volume": sf(row.get("volume") or row.get("Volume") or (vals[5] if len(vals) > 5 else 0)),
                }
            )
    return [r for r in rows if r["close"] > 0][-limit:]


def true_ranges(rows: list[dict[str, float]]) -> list[float]:
    trs: list[float] = []
    for i, r in enumerate(rows):
        if i == 0:
            trs.append(max(0.0, r["high"] - r["low"]))
            continue
        prev = rows[i - 1]["close"]
        trs.append(max(r["high"] - r["low"], abs(r["high"] - prev), abs(r["low"] - prev)))
    return trs


def adx(rows: list[dict[str, float]], period: int = 14) -> float:
    if len(rows) < period + 2:
        return 0.0
    plus_dm: list[float] = []
    minus_dm: list[float] = []
    trs = true_ranges(rows)
    for i in range(1, len(rows)):
        up = rows[i]["high"] - rows[i - 1]["high"]
        down = rows[i - 1]["low"] - rows[i]["low"]
        plus_dm.append(up if up > down and up > 0 else 0.0)
        minus_dm.append(down if down > up and down > 0 else 0.0)
    dxs: list[float] = []
    for i in range(period, len(rows)):
        tr = sum(trs[i - period + 1 : i + 1])
        if tr <= 0:
            continue
        pdi = 100.0 * sum(plus_dm[i - period : i]) / tr
        mdi = 100.0 * sum(minus_dm[i - period : i]) / tr
        denom = pdi + mdi
        dxs.append(100.0 * abs(pdi - mdi) / denom if denom else 0.0)
    return statistics.fmean(dxs[-period:]) if dxs else 0.0


def structure(closes: list[float], lookback: int = 8) -> str:
    if len(closes) < lookback * 3:
        return "unknown"
    chunks = [closes[-lookback * 3 : -lookback * 2], closes[-lookback * 2 : -lookback], closes[-lookback:]]
    highs = [max(c) for c in chunks]
    lows = [min(c) for c in chunks]
    if highs[2] > highs[1] > highs[0] and lows[2] > lows[1] > lows[0]:
        return "HH_HL"
    if highs[2] < highs[1] < highs[0] and lows[2] < lows[1] < lows[0]:
        return "LH_LL"
    return "range"


def classify_symbol(symbol: str, timeframe: str = "4h") -> dict[str, Any]:
    rows = read_ohlcv(symbol, timeframe)
    if len(rows) < 60:
        return {"symbol": symbol, "timeframe": timeframe, "regime": "unknown", "score": 0, "reason": "insufficient_data", "metrics": {"samples": len(rows)}}
    closes = [r["close"] for r in rows]
    vols = [r["volume"] for r in rows]
    last = closes[-1]
    ema20 = ema(closes[-80:], 20)
    ema50 = ema(closes[-120:], 50)
    ema200 = ema(closes[-240:], 200) if len(closes) >= 200 else ema(closes, min(120, len(closes)))
    atr = statistics.fmean(true_ranges(rows)[-14:])
    atr_pct = atr / last * 100.0 if last else 0.0
    returns = [(closes[i] / closes[i - 1] - 1.0) for i in range(1, len(closes)) if closes[i - 1]]
    realized_vol = statistics.pstdev(returns[-30:]) * math.sqrt(30) * 100.0 if len(returns) >= 30 else 0.0
    adx14 = adx(rows)
    st = structure(closes)
    vol_ratio = (vols[-1] / max(1e-9, statistics.fmean(vols[-30:]))) if len(vols) >= 30 else 1.0

    regime = "range"
    reasons: list[str] = []
    if atr_pct >= 5.0 or realized_vol >= 18.0:
        regime = "high_volatility"
        reasons.append("volatility_extreme")
    elif last > ema20 > ema50 and last > ema200 and st in {"HH_HL", "range"} and adx14 >= 16:
        regime = "bull_trend"
        reasons.append("ema_stack_bull")
    elif last < ema20 < ema50 and last < ema200 and st in {"LH_LL", "range"} and adx14 >= 16:
        regime = "bear_trend"
        reasons.append("ema_stack_bear")
    else:
        regime = "range"
        reasons.append("trend_not_confirmed")
    if vol_ratio < 0.45:
        reasons.append("low_liquidity_proxy")
    risk_off = regime == "high_volatility" or (regime == "bear_trend" and atr_pct >= 3.0)
    score = min(100.0, max(0.0, 35 + adx14 + (20 if regime in {"bull_trend", "bear_trend"} else 5) - max(0, atr_pct - 4) * 5))
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "regime": regime,
        "risk_off": risk_off,
        "score": round(score, 2),
        "reason": "+".join(reasons),
        "metrics": {
            "samples": len(rows),
            "last": round(last, 8),
            "ema20": round(ema20, 8),
            "ema50": round(ema50, 8),
            "ema200": round(ema200, 8),
            "adx14": round(adx14, 3),
            "atr_pct": round(atr_pct, 3),
            "realized_vol_pct": round(realized_vol, 3),
            "volume_ratio": round(vol_ratio, 3),
            "structure": st,
        },
    }


def merge(items: list[dict[str, Any]]) -> dict[str, Any]:
    if not items:
        return {"regime": "unknown", "risk_off": False, "score": 0, "reason": "no_symbols"}
    if any(i.get("risk_off") for i in items):
        regime = "risk_off"
    elif any(i.get("regime") == "bear_trend" for i in items):
        regime = "bear_trend"
    elif all(i.get("regime") == "bull_trend" for i in items if i.get("regime") != "unknown"):
        regime = "bull_trend"
    elif any(i.get("regime") == "bull_trend" for i in items):
        regime = "mixed_bull"
    else:
        regime = "range"
    return {
        "regime": regime,
        "risk_off": regime == "risk_off",
        "score": round(statistics.fmean([sf(i.get("score")) for i in items]), 2),
        "reason": "merged_conservative",
    }


def run() -> dict[str, Any]:
    cfg = json.loads(CFG_PATH.read_text()) if CFG_PATH.exists() else {}
    symbols = cfg.get("symbols") or ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    timeframe = ((cfg.get("market_regime") or {}).get("timeframe")) or "4h"
    items = [classify_symbol(str(sym), timeframe) for sym in symbols]
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "timeframe": timeframe,
        "symbols": items,
        "overall": merge(items),
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps({"ok": True, "path": str(OUT_FILE), "overall": out["overall"]}, ensure_ascii=False))
    return out


if __name__ == "__main__":
    run()
