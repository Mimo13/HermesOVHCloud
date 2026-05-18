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
    symbol: str = "SOLUSDT"
    max_trades_per_day: int = 2
    position_size_pct: float = 0.25
    min_position_usd: float = 10.0
    fib_entry: float = 0.618
    fib_sl: float = 0.75
    min_daily_swing_pct: float = 3.0
    max_daily_swing_pct: float = 12.0
    lookback_5m: int = 120
    require_daily_extreme: bool = True


def load_rows(path: Path) -> list[dict]:
    rows: list[dict] = []
    with path.open() as f:
        for r in csv.DictReader(f):
            try:
                rows.append(
                    {
                        "ts": r.get("timestamp_utc") or r.get("ts") or "",
                        "open": float(r.get("open") or 0),
                        "high": float(r.get("high") or 0),
                        "low": float(r.get("low") or 0),
                        "close": float(r.get("close") or 0),
                        "symbol": r.get("instrument") or r.get("symbol") or "",
                    }
                )
            except Exception:
                continue
    return rows


def is_extreme_daily(d1: list[dict], cfg: Cfg) -> tuple[bool, str]:
    if len(d1) < 8:
        return False, "NO_D1_DATA"
    last = d1[-1]
    prev = d1[-2]
    prev6 = d1[-7:-1]
    hi = max(x["high"] for x in prev6)
    lo = min(x["low"] for x in prev6)
    if hi <= 0 or lo <= 0:
        return False, "BAD_D1_RANGE"
    swing_pct = (hi / lo - 1.0) * 100.0
    accel = prev["close"] > hi * 0.995
    decel = last["close"] < last["open"] or last["high"] >= prev["high"] * 0.999
    extreme = (decel or accel) and (cfg.min_daily_swing_pct <= swing_pct <= cfg.max_daily_swing_pct)
    return extreme, f"D1_SWING_{swing_pct:.2f}_A{int(accel)}D{int(decel)}"


def h1_reversal_levels(h1: list[dict], cfg: Cfg) -> tuple[bool, float, float, str]:
    if len(h1) < 20:
        return False, 0.0, 0.0, "NO_H1_DATA"
    seg = h1[-16:]
    hi = max(x["high"] for x in seg)
    lo = min(x["low"] for x in seg)
    if hi <= lo:
        return False, 0.0, 0.0, "BAD_H1_RANGE"
    fib_618 = hi - (hi - lo) * cfg.fib_entry
    fib_750 = hi - (hi - lo) * cfg.fib_sl
    # Relaxed trend flip: break prev high OR sequence of rising lows
    tail = seg[-6:]
    break_prev_high = tail[-1]["close"] > tail[-2]["high"] * 0.998
    rising_lows = tail[-1]["low"] > tail[-3]["low"] and tail[-2]["low"] > tail[-4]["low"]
    flip = break_prev_high or rising_lows
    return flip, fib_618, fib_750, "H1_FLIP_OK" if flip else "H1_NO_FLIP"


def run(c5: list[dict], h1: list[dict], d1: list[dict], cfg: Cfg, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    dlog = out_dir / "decisions_log.csv"
    tlog = out_dir / "trades_log.csv"
    summary = out_dir / "summary.json"

    balance = cfg.initial_balance
    peak = balance
    max_dd = 0.0
    wins = losses = trades = 0
    day_count: dict[str, int] = {}
    pos = None

    d1_ok, d1_reason = is_extreme_daily(d1, cfg)
    h1_ok, fib_618, fib_750, h1_reason = h1_reversal_levels(h1, cfg)

    with dlog.open("w", newline="") as df, tlog.open("w", newline="") as tf:
        dw = csv.DictWriter(df, fieldnames=["ts", "symbol", "action", "reason", "price", "entry", "sl", "tp", "balance"])
        tw = csv.DictWriter(tf, fieldnames=["ts", "side", "qty", "usd_amount", "pnl", "symbol", "entry", "exit", "sl", "tp", "reason"])
        dw.writeheader()
        tw.writeheader()

        for i in range(max(4, len(c5) - cfg.lookback_5m), len(c5)):
            row = c5[i]
            ts = row["ts"]
            day = ts[:10] if ts else "unknown"
            day_count.setdefault(day, 0)

            mark = balance if pos is None else balance + pos["qty"] * (row["close"] - pos["entry"])
            peak = max(peak, mark)
            if peak > 0:
                max_dd = max(max_dd, (peak - mark) / peak * 100.0)

            if pos is not None:
                exit_price = None
                reason = None
                if row["low"] <= pos["sl"]:
                    exit_price = pos["sl"]
                    reason = "SL_FIB_075"
                elif row["high"] >= pos["tp"]:
                    exit_price = pos["tp"]
                    reason = "TP_H1_EXTREME"
                if exit_price is not None:
                    ret = (exit_price - pos["entry"]) / max(pos["entry"], 1e-9)
                    pnl = pos["usd"] * ret
                    balance += pnl
                    trades += 1
                    wins += 1 if pnl > 0 else 0
                    losses += 1 if pnl < 0 else 0
                    tw.writerow({"ts": ts, "side": "SELL", "qty": round(pos["qty"], 8), "usd_amount": round(pos["usd"], 2), "pnl": round(pnl, 4), "symbol": cfg.symbol, "entry": round(pos["entry"], 6), "exit": round(exit_price, 6), "sl": round(pos["sl"], 6), "tp": round(pos["tp"], 6), "reason": reason})
                    dw.writerow({"ts": ts, "symbol": cfg.symbol, "action": "SELL", "reason": reason, "price": round(exit_price, 6), "entry": round(pos["entry"], 6), "sl": round(pos["sl"], 6), "tp": round(pos["tp"], 6), "balance": round(balance, 2)})
                    pos = None
                continue

            daily_gate = d1_ok or (not cfg.require_daily_extreme)
            if not daily_gate or not h1_ok:
                dw.writerow({"ts": ts, "symbol": cfg.symbol, "action": "HOLD", "reason": f"{d1_reason}|{h1_reason}", "price": round(row["close"], 6), "entry": "", "sl": "", "tp": "", "balance": round(balance, 2)})
                continue
            if day_count[day] >= cfg.max_trades_per_day:
                continue

            # M5 trigger: break of micro structure after touching fib 0.618 zone
            touched = row["low"] <= fib_618 * 1.004
            m5_break = c5[i]["close"] > c5[i - 1]["high"] * 0.999
            if touched and m5_break:
                entry = row["close"]
                sl = min(fib_750, entry * 0.995)
                tp = max(entry + (entry - sl) * 1.4, max(x["high"] for x in h1[-16:]))
                usd = max(cfg.min_position_usd, balance * cfg.position_size_pct)
                qty = usd / max(entry, 1e-9)
                pos = {"entry": entry, "qty": qty, "usd": usd, "sl": sl, "tp": tp}
                day_count[day] += 1
                tw.writerow({"ts": ts, "side": "BUY", "qty": round(qty, 8), "usd_amount": round(usd, 2), "pnl": 0, "symbol": cfg.symbol, "entry": round(entry, 6), "exit": "", "sl": round(sl, 6), "tp": round(tp, 6), "reason": "D1_H1_M5_LONG"})
                dw.writerow({"ts": ts, "symbol": cfg.symbol, "action": "BUY", "reason": "D1_H1_M5_LONG", "price": round(entry, 6), "entry": round(entry, 6), "sl": round(sl, 6), "tp": round(tp, 6), "balance": round(balance, 2)})

    out = {
        "initial_balance": cfg.initial_balance,
        "final_balance": round(balance, 2),
        "total_pnl": round(balance - cfg.initial_balance, 2),
        "total_trades": trades,
        "wins": wins,
        "losses": losses,
        "win_rate_percent": round((wins / max(1, trades)) * 100, 2),
        "position_value": round((pos["qty"] * c5[-1]["close"]) if pos is not None and c5 else 0.0, 2),
        "max_drawdown_percent": round(max_dd, 4),
        "symbol": cfg.symbol,
        "timeframe": "5m/1h/1d",
        "context": {"daily_ok": d1_ok, "daily_reason": d1_reason, "h1_ok": h1_ok, "h1_reason": h1_reason, "fib_618": round(fib_618, 6), "fib_750": round(fib_750, 6)},
        "config": asdict(cfg),
        "outputs": {"decisions_log": str(dlog), "trades_log": str(tlog), "summary_json": str(summary)},
    }
    summary.write_text(json.dumps(out, indent=2))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-5m", required=True)
    ap.add_argument("--input-1h", required=True)
    ap.add_argument("--input-1d", required=True)
    ap.add_argument("--config")
    ap.add_argument("--output-dir", required=True)
    args = ap.parse_args()

    cfg = Cfg()
    if args.config:
        raw = json.loads(Path(args.config).read_text())
        for k, v in raw.items():
            if hasattr(cfg, k):
                setattr(cfg, k, v)
    out = run(load_rows(Path(args.input_5m)), load_rows(Path(args.input_1h)), load_rows(Path(args.input_1d)), cfg, Path(args.output_dir))
    print(json.dumps(out))


if __name__ == "__main__":
    main()
