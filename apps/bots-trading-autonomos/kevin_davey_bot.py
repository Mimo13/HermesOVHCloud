#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Cfg:
    initial_balance: float = 100.0
    position_size_pct: float = 0.20
    ema_period: int = 40
    atr_period: int = 21
    atr_sl_mult: float = 2.0
    rr: float = 1.0
    max_trades_per_day: int = 2
    min_position_usd: float = 10.0
    symbol: str = "BTCUSDT"


def load_rows(path: Path):
    rows = []
    with path.open() as f:
        for r in csv.DictReader(f):
            try:
                rows.append({
                    "ts": r.get("timestamp_utc") or r.get("ts") or "",
                    "open": float(r.get("open") or 0),
                    "high": float(r.get("high") or 0),
                    "low": float(r.get("low") or 0),
                    "close": float(r.get("close") or 0),
                    "symbol": r.get("instrument") or r.get("symbol") or "BTCUSDT",
                })
            except Exception:
                continue
    return rows


def ema_series(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    alpha = 2.0 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(alpha * v + (1 - alpha) * out[-1])
    return out


def atr_series(rows: list[dict], period: int) -> list[float]:
    if not rows:
        return []
    trs = []
    for i, row in enumerate(rows):
        if i == 0:
            trs.append(row["high"] - row["low"])
            continue
        prev_close = rows[i - 1]["close"]
        tr = max(
            row["high"] - row["low"],
            abs(row["high"] - prev_close),
            abs(row["low"] - prev_close),
        )
        trs.append(tr)
    out = []
    for i, tr in enumerate(trs):
        if i == 0:
            out.append(tr)
            continue
        if i < period:
            out.append(sum(trs[: i + 1]) / (i + 1))
        else:
            out.append((out[-1] * (period - 1) + tr) / period)
    return out


def run(rows: list[dict], cfg: Cfg, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    dlog = out_dir / "decisions_log.csv"
    tlog = out_dir / "trades_log.csv"
    summary = out_dir / "summary.json"

    closes = [r["close"] for r in rows]
    ema40 = ema_series(closes, cfg.ema_period)
    atr21 = atr_series(rows, cfg.atr_period)

    balance = cfg.initial_balance
    equity_peak = cfg.initial_balance
    max_drawdown_pct = 0.0
    wins = losses = trades = 0
    day_count = {}
    pending_signal = None
    pos = None

    with dlog.open("w", newline="") as df, tlog.open("w", newline="") as tf:
        dw = csv.DictWriter(
            df,
            fieldnames=["ts", "symbol", "action", "reason", "price", "ema40", "atr21", "balance"],
        )
        tw = csv.DictWriter(
            tf,
            fieldnames=["ts", "side", "qty", "usd_amount", "pnl", "symbol", "entry", "exit", "sl", "tp", "reason"],
        )
        dw.writeheader()
        tw.writeheader()

        for i, row in enumerate(rows):
            ts = row["ts"]
            day = ts[:10] if ts else "unknown"
            day_count.setdefault(day, 0)
            mark_equity = balance
            if pos is not None:
                mark_equity += pos["qty"] * (row["close"] - pos["entry"])
            equity_peak = max(equity_peak, mark_equity)
            if equity_peak > 0:
                max_drawdown_pct = max(max_drawdown_pct, (equity_peak - mark_equity) / equity_peak * 100.0)

            if pending_signal is not None and pos is None:
                entry = row["open"] or row["close"]
                usd = max(cfg.min_position_usd, balance * cfg.position_size_pct)
                qty = usd / max(entry, 1e-9)
                atr = pending_signal["atr"]
                risk_per_unit = atr * cfg.atr_sl_mult
                pos = {
                    "entry": entry,
                    "qty": qty,
                    "usd": usd,
                    "symbol": row["symbol"],
                    "sl": entry - risk_per_unit,
                    "tp": entry + risk_per_unit * cfg.rr,
                }
                tw.writerow({
                    "ts": ts,
                    "side": "BUY",
                    "qty": round(qty, 8),
                    "usd_amount": round(usd, 2),
                    "pnl": 0,
                    "symbol": row["symbol"],
                    "entry": round(entry, 6),
                    "exit": "",
                    "sl": round(pos["sl"], 6),
                    "tp": round(pos["tp"], 6),
                    "reason": "KEVIN_DAVEY_NEXT_OPEN",
                })
                dw.writerow({
                    "ts": ts,
                    "symbol": row["symbol"],
                    "action": "BUY",
                    "reason": "KEVIN_DAVEY_NEXT_OPEN",
                    "price": round(entry, 6),
                    "ema40": round(ema40[i], 6),
                    "atr21": round(atr, 6),
                    "balance": round(balance, 2),
                })
                pending_signal = None

            if pos is not None:
                exit_price = None
                reason = None
                if row["low"] <= pos["sl"]:
                    exit_price = pos["sl"]
                    reason = "SL_2ATR"
                elif row["high"] >= pos["tp"]:
                    exit_price = pos["tp"]
                    reason = "TP_1R"
                if exit_price is not None:
                    ret = (exit_price - pos["entry"]) / max(pos["entry"], 1e-9)
                    pnl = pos["usd"] * ret
                    balance += pnl
                    trades += 1
                    wins += 1 if pnl > 0 else 0
                    losses += 1 if pnl < 0 else 0
                    tw.writerow({
                        "ts": ts,
                        "side": "SELL",
                        "qty": round(pos["qty"], 8),
                        "usd_amount": round(pos["usd"], 2),
                        "pnl": round(pnl, 4),
                        "symbol": pos["symbol"],
                        "entry": round(pos["entry"], 6),
                        "exit": round(exit_price, 6),
                        "sl": round(pos["sl"], 6),
                        "tp": round(pos["tp"], 6),
                        "reason": reason,
                    })
                    dw.writerow({
                        "ts": ts,
                        "symbol": pos["symbol"],
                        "action": "SELL",
                        "reason": reason,
                        "price": round(exit_price, 6),
                        "ema40": round(ema40[i], 6),
                        "atr21": round(atr21[i], 6),
                        "balance": round(balance, 2),
                    })
                    pos = None

            if pos is not None or pending_signal is not None:
                continue
            if i < max(cfg.ema_period, cfg.atr_period) + 2 or i >= len(rows) - 1:
                continue
            if day_count[day] >= cfg.max_trades_per_day:
                continue

            rule1 = rows[i - 2]["high"] > rows[i - 1]["high"]
            rule2 = rows[i - 2]["low"] < rows[i - 1]["low"]
            rule3 = rows[i]["close"] > rows[i - 1]["high"]
            trend_ok = rows[i]["close"] > ema40[i]
            atr_ok = atr21[i] > 0

            if rule1 and rule2 and rule3 and trend_ok and atr_ok:
                pending_signal = {"atr": atr21[i]}
                day_count[day] += 1
                dw.writerow({
                    "ts": ts,
                    "symbol": row["symbol"],
                    "action": "SIGNAL",
                    "reason": "KD_PATTERN_EMA40",
                    "price": round(row["close"], 6),
                    "ema40": round(ema40[i], 6),
                    "atr21": round(atr21[i], 6),
                    "balance": round(balance, 2),
                })

    position_value = 0.0
    if pos is not None and rows:
        position_value = pos["qty"] * rows[-1]["close"]
    out = {
        "initial_balance": cfg.initial_balance,
        "final_balance": round(balance, 2),
        "total_pnl": round(balance - cfg.initial_balance, 2),
        "total_trades": trades,
        "wins": wins,
        "losses": losses,
        "win_rate_percent": round((wins / max(1, trades)) * 100, 2),
        "position_value": round(position_value, 2),
        "max_drawdown_percent": round(max_drawdown_pct, 4),
        "symbol": cfg.symbol,
        "timeframe": "4h",
        "config": asdict(cfg),
        "outputs": {
            "decisions_log": str(dlog),
            "trades_log": str(tlog),
            "summary_json": str(summary),
        },
    }
    summary.write_text(json.dumps(out, indent=2))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--config")
    p.add_argument("--output-dir", required=True)
    a = p.parse_args()
    cfg = Cfg()
    if a.config:
        data = json.loads(Path(a.config).read_text())
        for k, v in data.items():
            if hasattr(cfg, k):
                setattr(cfg, k, v)
    rows = load_rows(Path(a.input))
    print(json.dumps(run(rows, cfg, Path(a.output_dir)), indent=2))


if __name__ == "__main__":
    main()
