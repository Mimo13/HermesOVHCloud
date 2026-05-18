#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg

ROOT = Path(os.getenv("BTA_ROOT", "/Users/mimo13/bots-trading-autonomos-runtime"))
DB_URL = os.getenv("DATABASE_URL", "postgresql:///bots_dashboard")
ORCH_CFG = ROOT / "orchestrator_config.json"
OUT_DIR = ROOT / "runtime" / "validation"
OUT_FILE = OUT_DIR / "bot_validation_report.json"


def sf(v: Any, d: float = 0.0) -> float:
    try:
        if v is None or v == "":
            return d
        return float(v)
    except Exception:
        return d


def compute_drawdown(equity: list[float]) -> float:
    if not equity:
        return 0.0
    peak = equity[0]
    worst = 0.0
    for x in equity:
        if x > peak:
            peak = x
        if peak > 0:
            dd = (peak - x) / peak * 100.0
            if dd > worst:
                worst = dd
    return worst


def slice_metrics(rows: list[tuple], initial_balance: float = 100.0) -> dict[str, Any]:
    closed = [(sf(pnl), res or "") for pnl, res in rows if (res or "") in ("WIN", "LOSS")]
    trades = len(closed)
    wins = sum(1 for _, r in closed if r == "WIN")
    losses = sum(1 for _, r in closed if r == "LOSS")
    gross_profit = sum(p for p, _ in closed if p > 0)
    gross_loss = -sum(p for p, _ in closed if p < 0)
    pf = gross_profit / gross_loss if gross_loss > 0 else (99.0 if gross_profit > 0 else 0.0)
    total_pnl = sum(p for p, _ in closed)
    wr = (wins / trades) if trades > 0 else 0.0
    eq = [initial_balance]
    cur = initial_balance
    for pnl, _ in closed:
        cur += pnl
        eq.append(cur)
    dd = compute_drawdown(eq)
    ret_dd = (total_pnl / dd) if dd > 0 else (total_pnl if total_pnl > 0 else -999.0)
    return {
        "trades": trades,
        "wins": wins,
        "losses": losses,
        "win_rate": round(wr, 4),
        "total_pnl": round(total_pnl, 6),
        "profit_factor": round(pf, 4),
        "max_drawdown_pct": round(dd, 4),
        "return_drawdown_ratio": round(ret_dd, 4),
    }


def walkforward_score(rows: list[tuple], window: int, step: int, min_pf: float, max_dd: float) -> tuple[float, int]:
    closed = [(sf(pnl), res or "") for pnl, res in rows if (res or "") in ("WIN", "LOSS")]
    if len(closed) < max(window, 10):
        return 0.0, 0
    passes = 0
    total = 0
    for start in range(0, max(1, len(closed) - window + 1), max(1, step)):
        chunk = closed[start:start + window]
        if len(chunk) < window:
            continue
        total += 1
        m = slice_metrics([(p, r) for p, r in chunk], 100.0)
        if m["profit_factor"] >= min_pf and m["max_drawdown_pct"] <= max_dd and m["total_pnl"] >= 0:
            passes += 1
    if total == 0:
        return 0.0, 0
    return round((passes / total) * 100.0, 2), total


def main() -> None:
    cfg = json.loads(ORCH_CFG.read_text()) if ORCH_CFG.exists() else {}
    vcfg = cfg.get("validation", {}) or {}
    bots = [b.get("name") for b in cfg.get("bots", []) if b.get("name")]

    oos_split = sf(vcfg.get("oos_split", 0.35), 0.35)
    min_oos_trades = int(sf(vcfg.get("min_oos_trades", 12), 12))
    min_pf = sf(vcfg.get("min_profit_factor", 1.1), 1.1)
    max_dd = sf(vcfg.get("max_drawdown_pct", 8.0), 8.0)
    min_ret_dd = sf(vcfg.get("min_return_drawdown_ratio", 0.2), 0.2)
    min_stability = sf(vcfg.get("min_stability_score", 55.0), 55.0)
    wf_window = int(sf(vcfg.get("walkforward_window_trades", 24), 24))
    wf_step = int(sf(vcfg.get("walkforward_step_trades", 8), 8))
    pcfg = vcfg.get("promotion_gate", {}) or {}
    promo_min_oos = int(sf(pcfg.get("min_oos_trades", 30), 30))
    promo_min_pf = sf(pcfg.get("min_profit_factor", 1.20), 1.20)
    promo_max_dd = sf(pcfg.get("max_drawdown_pct", 6.0), 6.0)
    promo_min_ret_dd = sf(pcfg.get("min_return_drawdown_ratio", 0.35), 0.35)
    promo_min_stability = sf(pcfg.get("min_stability_score", 60.0), 60.0)

    items: list[dict[str, Any]] = []
    with psycopg.connect(DB_URL) as c:
        with c.cursor() as cur:
            for bot in bots:
                cur.execute(
                    """select pnl_usd, result
                       from trades
                       where bot_name=%s and result in ('WIN','LOSS')
                       order by ts asc""",
                    [bot],
                )
                rows = cur.fetchall() or []
                total = len(rows)
                split_idx = int(total * (1.0 - oos_split))
                split_idx = max(0, min(total, split_idx))
                is_rows = rows[:split_idx]
                oos_rows = rows[split_idx:]
                is_m = slice_metrics(is_rows, 100.0)
                oos_m = slice_metrics(oos_rows, 100.0)
                stability_score, wf_windows = walkforward_score(rows, wf_window, wf_step, min_pf, max_dd)

                gate = (
                    oos_m["trades"] >= min_oos_trades
                    and oos_m["profit_factor"] >= min_pf
                    and oos_m["max_drawdown_pct"] <= max_dd
                    and oos_m["return_drawdown_ratio"] >= min_ret_dd
                    and stability_score >= min_stability
                )
                promotion_gate = (
                    oos_m["trades"] >= promo_min_oos
                    and oos_m["profit_factor"] >= promo_min_pf
                    and oos_m["max_drawdown_pct"] <= promo_max_dd
                    and oos_m["return_drawdown_ratio"] >= promo_min_ret_dd
                    and stability_score >= promo_min_stability
                )
                reasons = []
                if oos_m["trades"] < min_oos_trades:
                    reasons.append("LOW_OOS_SAMPLE")
                if oos_m["profit_factor"] < min_pf:
                    reasons.append("OOS_PF_LOW")
                if oos_m["max_drawdown_pct"] > max_dd:
                    reasons.append("OOS_DD_HIGH")
                if oos_m["return_drawdown_ratio"] < min_ret_dd:
                    reasons.append("OOS_RET_DD_LOW")
                if stability_score < min_stability:
                    reasons.append("WF_STABILITY_LOW")
                promotion_reasons = []
                if oos_m["trades"] < promo_min_oos:
                    promotion_reasons.append("PROMO_LOW_OOS_SAMPLE")
                if oos_m["profit_factor"] < promo_min_pf:
                    promotion_reasons.append("PROMO_PF_LOW")
                if oos_m["max_drawdown_pct"] > promo_max_dd:
                    promotion_reasons.append("PROMO_DD_HIGH")
                if oos_m["return_drawdown_ratio"] < promo_min_ret_dd:
                    promotion_reasons.append("PROMO_RET_DD_LOW")
                if stability_score < promo_min_stability:
                    promotion_reasons.append("PROMO_STABILITY_LOW")

                items.append(
                    {
                        "bot_name": bot,
                        "gate": bool(gate),
                        "promotion_gate": bool(promotion_gate),
                        "reasons": reasons or ["PASS"],
                        "promotion_reasons": promotion_reasons or ["PROMOTION_PASS"],
                        "oos_trades": oos_m["trades"],
                        "oos_profit_factor": oos_m["profit_factor"],
                        "oos_max_drawdown_pct": oos_m["max_drawdown_pct"],
                        "oos_return_drawdown_ratio": oos_m["return_drawdown_ratio"],
                        "stability_score": stability_score,
                        "walkforward_windows": wf_windows,
                        "is_metrics": is_m,
                        "oos_metrics": oos_m,
                    }
                )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "config": {
            "oos_split": oos_split,
            "min_oos_trades": min_oos_trades,
            "min_profit_factor": min_pf,
            "max_drawdown_pct": max_dd,
            "min_return_drawdown_ratio": min_ret_dd,
            "min_stability_score": min_stability,
            "walkforward_window_trades": wf_window,
            "walkforward_step_trades": wf_step,
            "promotion_gate": {
                "min_oos_trades": promo_min_oos,
                "min_profit_factor": promo_min_pf,
                "max_drawdown_pct": promo_max_dd,
                "min_return_drawdown_ratio": promo_min_ret_dd,
                "min_stability_score": promo_min_stability,
            },
        },
        "items": items,
    }
    OUT_FILE.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps({"ok": True, "path": str(OUT_FILE), "items": len(items)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
