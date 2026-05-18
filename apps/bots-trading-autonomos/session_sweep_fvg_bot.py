#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


@dataclass
class Cfg:
    initial_balance: float = 100.0
    symbol: str = "SOLUSDT"
    tz: str = "Europe/Madrid"
    london_start: str = "09:00"
    london_end: str = "11:00"
    ny_start: str = "14:00"
    ny_end: str = "16:30"
    max_trades_per_session: int = 2
    allow_reentry: bool = True
    position_size_pct: float = 0.2
    min_position_usd: float = 10.0
    rr: float = 2.0
    sweep_lookback_h1: int = 24


def _load_rows(path: Path) -> list[dict]:
    out = []
    with path.open() as f:
        for r in csv.DictReader(f):
            try:
                out.append({
                    "ts": r.get("timestamp_utc") or r.get("ts") or "",
                    "open": float(r.get("open") or 0),
                    "high": float(r.get("high") or 0),
                    "low": float(r.get("low") or 0),
                    "close": float(r.get("close") or 0),
                })
            except Exception:
                continue
    return out


def _parse_hhmm(v: str) -> tuple[int, int]:
    h, m = v.split(":")
    return int(h), int(m)


def _in_sessions(ts: str, cfg: Cfg) -> tuple[bool, str]:
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(ZoneInfo(cfg.tz))
    hhmm = dt.hour * 60 + dt.minute
    ls, le = _parse_hhmm(cfg.london_start), _parse_hhmm(cfg.london_end)
    ns, ne = _parse_hhmm(cfg.ny_start), _parse_hhmm(cfg.ny_end)
    lm0, lm1 = ls[0] * 60 + ls[1], le[0] * 60 + le[1]
    nm0, nm1 = ns[0] * 60 + ns[1], ne[0] * 60 + ne[1]
    if lm0 <= hhmm <= lm1:
        return True, "LONDON"
    if nm0 <= hhmm <= nm1:
        return True, "NY"
    return False, "OFF"


def _h1_levels(h1: list[dict], cfg: Cfg) -> tuple[float, float]:
    seg = h1[-cfg.sweep_lookback_h1:] if len(h1) >= cfg.sweep_lookback_h1 else h1
    return max(x["high"] for x in seg), min(x["low"] for x in seg)


def _fvg_bear(a: dict, b: dict, c: dict) -> bool:
    return a["low"] > c["high"] and b["close"] < b["open"]


def _fvg_bull(a: dict, b: dict, c: dict) -> bool:
    return a["high"] < c["low"] and b["close"] > b["open"]


def run(m1: list[dict], h1: list[dict], cfg: Cfg, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    dlog = out_dir / "decisions_log.csv"
    tlog = out_dir / "trades_log.csv"
    summary = out_dir / "summary.json"

    h1_high, h1_low = _h1_levels(h1, cfg)
    balance = cfg.initial_balance
    peak = balance
    max_dd = 0.0
    wins = losses = trades = 0
    per_session: dict[str, int] = {}
    per_session_losses: dict[str, int] = {}
    pos = None

    with dlog.open("w", newline="") as df, tlog.open("w", newline="") as tf:
        dw = csv.DictWriter(df, fieldnames=["ts", "session", "action", "reason", "price", "entry", "sl", "tp", "balance"])
        tw = csv.DictWriter(tf, fieldnames=["ts", "side", "qty", "usd_amount", "pnl", "entry", "exit", "sl", "tp", "reason"])
        dw.writeheader()
        tw.writeheader()

        for i in range(3, len(m1)):
            c = m1[i]
            ok, sess = _in_sessions(c["ts"], cfg)
            day = c["ts"][:10]
            skey = f"{day}_{sess}"
            per_session.setdefault(skey, 0)
            per_session_losses.setdefault(skey, 0)

            mark = balance if pos is None else balance + pos["qty"] * (c["close"] - pos["entry"])
            peak = max(peak, mark)
            max_dd = max(max_dd, ((peak - mark) / peak * 100.0) if peak > 0 else 0.0)

            if pos is not None:
                exit_price = None
                reason = None
                if c["low"] <= pos["sl"]:
                    exit_price = pos["sl"]; reason = "SL"
                elif c["high"] >= pos["tp"]:
                    exit_price = pos["tp"]; reason = "TP"
                if exit_price is not None:
                    pnl = pos["usd"] * ((exit_price - pos["entry"]) / max(pos["entry"], 1e-9))
                    balance += pnl
                    trades += 1
                    wins += 1 if pnl > 0 else 0
                    losses += 1 if pnl < 0 else 0
                    if pnl < 0:
                        per_session_losses[skey] += 1
                    tw.writerow({"ts": c["ts"], "side": "SELL", "qty": round(pos["qty"], 8), "usd_amount": round(pos["usd"], 2), "pnl": round(pnl, 4), "entry": round(pos["entry"], 6), "exit": round(exit_price, 6), "sl": round(pos["sl"], 6), "tp": round(pos["tp"], 6), "reason": reason})
                    dw.writerow({"ts": c["ts"], "session": sess, "action": "SELL", "reason": reason, "price": round(exit_price, 6), "entry": round(pos["entry"], 6), "sl": round(pos["sl"], 6), "tp": round(pos["tp"], 6), "balance": round(balance, 2)})
                    pos = None
                continue

            if not ok:
                continue
            if per_session[skey] >= cfg.max_trades_per_session:
                continue
            if not cfg.allow_reentry and per_session_losses[skey] > 0:
                continue
            if cfg.allow_reentry and per_session_losses[skey] > 1:
                continue

            a, b, cc = m1[i - 2], m1[i - 1], m1[i]
            swept_high = cc["high"] > h1_high * 1.0003
            swept_low = cc["low"] < h1_low * 0.9997
            short_setup = swept_high and _fvg_bear(a, b, cc)
            long_setup = swept_low and _fvg_bull(a, b, cc)
            if not short_setup and not long_setup:
                continue

            entry = cc["close"]
            if short_setup:
                sl = max(cc["high"], h1_high)
                tp = entry - (sl - entry) * cfg.rr
                side = "SELL"
            else:
                sl = min(cc["low"], h1_low)
                tp = entry + (entry - sl) * cfg.rr
                side = "BUY"
            if sl == entry:
                continue
            usd = max(cfg.min_position_usd, balance * cfg.position_size_pct)
            qty = usd / max(entry, 1e-9)
            pos = {"entry": entry, "sl": sl, "tp": tp, "usd": usd, "qty": qty, "side": side}
            per_session[skey] += 1
            tw.writerow({"ts": c["ts"], "side": side, "qty": round(qty, 8), "usd_amount": round(usd, 2), "pnl": 0, "entry": round(entry, 6), "exit": "", "sl": round(sl, 6), "tp": round(tp, 6), "reason": "SWEEP_FVG"})
            dw.writerow({"ts": c["ts"], "session": sess, "action": side, "reason": "SWEEP_FVG", "price": round(entry, 6), "entry": round(entry, 6), "sl": round(sl, 6), "tp": round(tp, 6), "balance": round(balance, 2)})

    out = {
        "initial_balance": cfg.initial_balance,
        "final_balance": round(balance, 2),
        "total_pnl": round(balance - cfg.initial_balance, 2),
        "total_trades": trades,
        "wins": wins,
        "losses": losses,
        "win_rate_percent": round((wins / max(1, trades)) * 100, 2),
        "position_value": round((pos["qty"] * m1[-1]["close"]) if pos else 0.0, 2),
        "max_drawdown_percent": round(max_dd, 4),
        "symbol": cfg.symbol,
        "timeframe": "1m/1h",
        "config": asdict(cfg),
        "outputs": {"decisions_log": str(dlog), "trades_log": str(tlog), "summary_json": str(summary)},
    }
    summary.write_text(json.dumps(out, indent=2))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-1m", required=True)
    ap.add_argument("--input-1h", required=True)
    ap.add_argument("--config")
    ap.add_argument("--output-dir", required=True)
    a = ap.parse_args()
    cfg = Cfg()
    if a.config:
        raw = json.loads(Path(a.config).read_text())
        for k, v in raw.items():
            if hasattr(cfg, k):
                setattr(cfg, k, v)
    out = run(_load_rows(Path(a.input_1m)), _load_rows(Path(a.input_1h)), cfg, Path(a.output_dir))
    print(json.dumps(out))


if __name__ == "__main__":
    main()

