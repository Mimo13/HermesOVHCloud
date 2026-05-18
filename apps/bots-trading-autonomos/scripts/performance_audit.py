#!/usr/bin/env python3
"""Build daily/regime performance tables and weekly bot health report."""
from __future__ import annotations

import json
import math
import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import psycopg

ROOT = Path(os.getenv("BTA_ROOT", "/Users/mimo13/bots-trading-autonomos-runtime"))
DB_URL = os.getenv("DATABASE_URL", "postgresql:///bots_dashboard")
REPORT_DIR = ROOT / "reports"
REPORT_FILE = REPORT_DIR / "weekly_bot_health.md"
CFG_PATH = ROOT / "orchestrator_config.json"


def sf(v: Any, d: float = 0.0) -> float:
    try:
        if v is None or v == "":
            return d
        return float(v)
    except Exception:
        return d


def max_drawdown(pnls: list[float], initial: float = 100.0) -> float:
    equity = initial
    peak = initial
    worst = 0.0
    for pnl in pnls:
        equity += pnl
        peak = max(peak, equity)
        if peak:
            worst = max(worst, (peak - equity) / peak * 100.0)
    return worst


def ratio_stats(pnls: list[float]) -> tuple[float, float]:
    if len(pnls) < 2:
        return 0.0, 0.0
    mean = sum(pnls) / len(pnls)
    stdev = math.sqrt(sum((x - mean) ** 2 for x in pnls) / len(pnls))
    downside = [x for x in pnls if x < 0]
    down_dev = math.sqrt(sum(x * x for x in downside) / len(downside)) if downside else 0.0
    sharpe = mean / stdev * math.sqrt(len(pnls)) if stdev else 0.0
    sortino = mean / down_dev * math.sqrt(len(pnls)) if down_dev else (9.99 if mean > 0 else 0.0)
    return sharpe, sortino


def decision(metrics: dict[str, Any]) -> tuple[str, list[str]]:
    reasons: list[str] = []
    closed = int(metrics["closed_trades"])
    pf = sf(metrics["profit_factor"])
    dd = sf(metrics["max_drawdown_pct"])
    exp = sf(metrics["expectancy_usd"])
    pnl = sf(metrics["pnl_usd"])
    if closed < 10:
        reasons.append("LOW_SAMPLE")
        return "PAPER_ONLY", reasons
    if dd >= 8 or (pnl < 0 and exp < 0):
        reasons.append("DRAWDOWN_OR_NEGATIVE_EXPECTANCY")
        return "PAUSE", reasons
    if pf < 1.0 or exp <= 0:
        reasons.append("EDGE_WEAK")
        return "REDUCE_SIZE", reasons
    if pf >= 1.25 and exp > 0 and dd < 4:
        reasons.append("ROBUST_WEEK")
        return "KEEP", reasons
    reasons.append("WATCH")
    return "PAPER_ONLY", reasons


def main() -> None:
    cfg = json.loads(CFG_PATH.read_text()) if CFG_PATH.exists() else {}
    active_bots = [b.get("name") for b in cfg.get("bots", []) if b.get("name")]
    if not active_bots:
        active_bots = [""]
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        conn.execute((ROOT / "sql" / "schema.sql").read_text())
        daily_rows = conn.execute(
            """
            select bot_name, date_trunc('day', ts)::date as day,
                   array_agg(coalesce(pnl_usd,0) order by ts) as pnls,
                   count(*) filter (where result in ('WIN','LOSS')) as closed,
                   count(*) filter (where result='WIN') as wins,
                   count(*) filter (where result='LOSS') as losses,
                   coalesce(sum(estimated_fee_usd),0) as fees,
                   coalesce(sum(estimated_slippage_usd),0) as slippage
            from trades
            where ts >= now() - interval '90 days'
              and bot_name = any(%s)
            group by 1,2
            """
            ,
            [active_bots],
        ).fetchall()
        for bot, day, pnls, closed, wins, losses, fees, slippage in daily_rows:
            pnls_f = [sf(x) for x in (pnls or [])]
            gross_profit = sum(x for x in pnls_f if x > 0)
            gross_loss = -sum(x for x in pnls_f if x < 0)
            pf = gross_profit / gross_loss if gross_loss > 0 else (99.0 if gross_profit > 0 else 0.0)
            pnl = sum(pnls_f)
            exp = pnl / max(1, int(closed or 0))
            wr = int(wins or 0) / max(1, int(closed or 0))
            sharpe, sortino = ratio_stats(pnls_f)
            metrics = {
                "pnl_usd": pnl,
                "closed_trades": int(closed or 0),
                "profit_factor": pf,
                "max_drawdown_pct": max_drawdown(pnls_f),
                "expectancy_usd": exp,
            }
            dec, reasons = decision(metrics)
            conn.execute(
                """
                insert into bot_performance_daily(day,bot_name,pnl_usd,closed_trades,wins,losses,win_rate,expectancy_usd,
                  profit_factor,max_drawdown_pct,sharpe,sortino,estimated_fees_usd,estimated_slippage_usd,decision,reason_codes,updated_at)
                values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())
                on conflict(day,bot_name) do update set
                  pnl_usd=excluded.pnl_usd, closed_trades=excluded.closed_trades, wins=excluded.wins, losses=excluded.losses,
                  win_rate=excluded.win_rate, expectancy_usd=excluded.expectancy_usd, profit_factor=excluded.profit_factor,
                  max_drawdown_pct=excluded.max_drawdown_pct, sharpe=excluded.sharpe, sortino=excluded.sortino,
                  estimated_fees_usd=excluded.estimated_fees_usd, estimated_slippage_usd=excluded.estimated_slippage_usd,
                  decision=excluded.decision, reason_codes=excluded.reason_codes, updated_at=now()
                """,
                [day, bot, pnl, int(closed or 0), int(wins or 0), int(losses or 0), wr, exp, pf, metrics["max_drawdown_pct"], sharpe, sortino, sf(fees), sf(slippage), dec, reasons],
            )

        regime_rows = conn.execute(
            """
            select bot_name, coalesce(entry_regime,'unknown') as regime,
                   array_agg(coalesce(pnl_usd,0) order by ts) as pnls,
                   count(*) filter (where result in ('WIN','LOSS')) as closed,
                   count(*) filter (where result='WIN') as wins,
                   count(*) filter (where result='LOSS') as losses
            from trades
            where result in ('WIN','LOSS')
              and bot_name = any(%s)
            group by 1,2
            """
            ,
            [active_bots],
        ).fetchall()
        for bot, regime, pnls, closed, wins, losses in regime_rows:
            pnls_f = [sf(x) for x in (pnls or [])]
            gross_profit = sum(x for x in pnls_f if x > 0)
            gross_loss = -sum(x for x in pnls_f if x < 0)
            pf = gross_profit / gross_loss if gross_loss > 0 else (99.0 if gross_profit > 0 else 0.0)
            pnl = sum(pnls_f)
            exp = pnl / max(1, int(closed or 0))
            wr = int(wins or 0) / max(1, int(closed or 0))
            conn.execute(
                """
                insert into bot_performance_regime(bot_name,regime,closed_trades,pnl_usd,wins,losses,win_rate,expectancy_usd,profit_factor,updated_at)
                values(%s,%s,%s,%s,%s,%s,%s,%s,%s,now())
                on conflict(bot_name,regime) do update set closed_trades=excluded.closed_trades,pnl_usd=excluded.pnl_usd,
                  wins=excluded.wins,losses=excluded.losses,win_rate=excluded.win_rate,expectancy_usd=excluded.expectancy_usd,
                  profit_factor=excluded.profit_factor,updated_at=now()
                """,
                [bot, regime, int(closed or 0), pnl, int(wins or 0), int(losses or 0), wr, exp, pf],
            )

        weekly = conn.execute(
            """
            select bot_name, coalesce(sum(pnl_usd),0), coalesce(sum(closed_trades),0), coalesce(sum(wins),0), coalesce(sum(losses),0),
                   coalesce(avg(expectancy_usd),0), coalesce(avg(profit_factor),0), coalesce(max(max_drawdown_pct),0),
                   mode() within group (order by decision)
            from bot_performance_daily
            where day >= current_date - interval '7 days'
              and bot_name = any(%s)
            group by 1
            order by 2 desc
            """
            ,
            [active_bots],
        ).fetchall()

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Weekly Bot Health",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat().replace('+00:00','Z')}",
        "",
        "| Bot | Decision | PnL 7d | Trades | WR | Expectancy | PF | Max DD |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for bot, pnl, trades, wins, losses, exp, pf, dd, dec in weekly:
        wr = int(wins or 0) / max(1, int(wins or 0) + int(losses or 0))
        lines.append(f"| {bot} | {dec or 'PAPER_ONLY'} | {sf(pnl):.2f} | {int(trades or 0)} | {wr*100:.1f}% | {sf(exp):.4f} | {sf(pf):.2f} | {sf(dd):.2f}% |")
    REPORT_FILE.write_text("\n".join(lines) + "\n")
    print(json.dumps({"ok": True, "report": str(REPORT_FILE), "items": len(weekly)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
