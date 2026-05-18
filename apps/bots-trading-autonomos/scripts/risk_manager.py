#!/usr/bin/env python3
"""Cross-bot risk manager for paper orchestration."""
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
CFG_PATH = ROOT / "orchestrator_config.json"
OUT_DIR = ROOT / "runtime" / "risk"
OUT_FILE = OUT_DIR / "risk_state.json"


def sf(v: Any, d: float = 0.0) -> float:
    try:
        if v is None or v == "":
            return d
        return float(v)
    except Exception:
        return d


def corr(a: list[float], b: list[float]) -> float:
    n = min(len(a), len(b))
    if n < 3:
        return 0.0
    x, y = a[-n:], b[-n:]
    mx = sum(x) / n
    my = sum(y) / n
    vx = sum((v - mx) ** 2 for v in x)
    vy = sum((v - my) ** 2 for v in y)
    if vx <= 0 or vy <= 0:
        return 0.0
    return sum((x[i] - mx) * (y[i] - my) for i in range(n)) / math.sqrt(vx * vy)


def run() -> dict[str, Any]:
    cfg = json.loads(CFG_PATH.read_text()) if CFG_PATH.exists() else {}
    active_bots = [b.get("name") for b in cfg.get("bots", []) if b.get("name")]
    if not active_bots:
        active_bots = [""]
    risk = cfg.get("risk", {}) or {}
    max_daily_loss = abs(sf(risk.get("max_daily_loss_usd"), 10.0))
    max_weekly_loss = abs(sf(risk.get("max_weekly_loss_usd"), 20.0))
    max_running = int(sf(risk.get("max_running_bots"), 4))
    max_positions = int(sf(risk.get("max_position_count"), 4))
    max_risk_trade_pct = sf(risk.get("max_risk_per_trade_pct"), 3.0)
    max_total_open_risk_pct = sf(risk.get("max_total_open_risk_pct"), 15.0)
    require_stop_loss = bool(risk.get("require_stop_loss", True))
    max_asset_exposure = sf(risk.get("max_asset_exposure_usd"), 140.0)
    max_corr = sf(risk.get("max_bot_correlation"), 0.70)
    events: list[dict[str, Any]] = []
    state: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "risk_mode": False,
        "kill_switch": False,
        "events": events,
        "limits": {
            "max_daily_loss_usd": max_daily_loss,
            "max_weekly_loss_usd": max_weekly_loss,
            "max_running_bots": max_running,
            "max_position_count": max_positions,
            "ideal_risk_per_trade_pct": sf(risk.get("ideal_risk_per_trade_pct"), 1.0),
            "max_risk_per_trade_pct": max_risk_trade_pct,
            "max_total_open_risk_pct": max_total_open_risk_pct,
            "require_stop_loss": require_stop_loss,
            "max_asset_exposure_usd": max_asset_exposure,
            "max_bot_correlation": max_corr,
        },
    }
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        conn.execute((ROOT / "sql" / "schema.sql").read_text())
        perf = conn.execute(
            """
            select coalesce(sum(pnl_usd) filter (where ts >= now() - interval '24 hours'),0),
                   coalesce(sum(pnl_usd) filter (where ts >= now() - interval '7 days'),0)
            from trades
            where bot_name = any(%s)
            """
            ,
            [active_bots],
        ).fetchone()
        day_pnl, week_pnl = sf(perf[0]), sf(perf[1])
        running = conn.execute("select count(*) from bot_status where is_running and bot_name = any(%s)", [active_bots]).fetchone()[0]
        open_trade_rows = conn.execute(
            """
            select bot_name, side, token_qty, usd_amount, raw
            from trades
            where bot_name = any(%s)
              and coalesce(result,'') = ''
              and side in ('BUY','LONG','SHORT')
            """,
            [active_bots],
        ).fetchall()
        exposures = conn.execute(
            """
            select regexp_replace(symbol, '(USDT|USDC|USD)$', '') as asset,
                   coalesce(sum(abs(qty * coalesce(mark_price, entry_price, 0))),0)
            from positions_open
            where bot_name = any(%s)
            group by 1
            """,
            [active_bots],
        ).fetchall()
        daily = conn.execute(
            """
            select bot_name, date_trunc('day', ts)::date as day, coalesce(sum(pnl_usd),0) as pnl
            from trades
            where result in ('WIN','LOSS') and ts >= now() - interval '30 days'
              and bot_name = any(%s)
            group by 1,2 order by 1,2
            """,
            [active_bots],
        ).fetchall()
        by_bot: dict[str, list[float]] = {}
        for bot, _day, pnl in daily:
            by_bot.setdefault(bot, []).append(sf(pnl))
        corr_pairs = []
        bots = sorted(by_bot)
        for i, a in enumerate(bots):
            for b in bots[i + 1 :]:
                c = corr(by_bot[a], by_bot[b])
                if c >= max_corr:
                    corr_pairs.append({"a": a, "b": b, "correlation": round(c, 4)})

        def add(sev: str, scope: str, event_type: str, message: str, details: dict[str, Any] | None = None, bot: str | None = None) -> None:
            item = {"severity": sev, "scope": scope, "event_type": event_type, "message": message, "details": details or {}, "bot_name": bot}
            events.append(item)
            conn.execute(
                "insert into risk_events(severity,scope,bot_name,event_type,message,details) values(%s,%s,%s,%s,%s,%s::jsonb)",
                [sev, scope, bot, event_type, message, json.dumps(details or {})],
            )

        if day_pnl <= -max_daily_loss:
            add("critical", "portfolio", "DAILY_LOSS_LIMIT", f"PnL 24h {day_pnl:.2f} <= -{max_daily_loss:.2f}", {"pnl_24h": day_pnl})
        if week_pnl <= -max_weekly_loss:
            add("critical", "portfolio", "WEEKLY_LOSS_LIMIT", f"PnL 7d {week_pnl:.2f} <= -{max_weekly_loss:.2f}", {"pnl_7d": week_pnl})
        if max_running > 0 and running > max_running:
            add("warning", "portfolio", "MAX_RUNNING_BOTS", f"{running} bots running > limit {max_running}", {"running": int(running)})
        if max_positions > 0 and len(open_trade_rows) > max_positions:
            add("warning", "portfolio", "MAX_OPEN_POSITIONS", f"{len(open_trade_rows)} open positions > limit {max_positions}", {"open_positions": len(open_trade_rows)})
        missing_stops = []
        total_open_risk_usd = 0.0
        per_trade_risk_rows = []
        for bot, side, qty, usd_amount, raw in open_trade_rows:
            raw = raw if isinstance(raw, dict) else {}
            entry = sf(raw.get("entry") or raw.get("entry_price") or raw.get("price"))
            sl = sf(raw.get("sl") or raw.get("stop_loss"))
            notional = sf(usd_amount)
            qty_f = sf(qty)
            if notional <= 0 and entry > 0 and qty_f > 0:
                notional = abs(entry * qty_f)
            if sl <= 0:
                if require_stop_loss:
                    missing_stops.append({"bot_name": bot, "side": side, "usd_amount": round(notional, 4)})
                continue
            if entry <= 0 or qty_f <= 0:
                continue
            risk_usd = abs(entry - sl) * abs(qty_f)
            risk_pct = risk_usd / max(notional, 1e-9) * 100.0 if notional > 0 else 0.0
            total_open_risk_usd += risk_usd
            per_trade_risk_rows.append({"bot_name": bot, "side": side, "risk_usd": round(risk_usd, 4), "risk_pct": round(risk_pct, 4), "notional_usd": round(notional, 4)})
            if max_risk_trade_pct > 0 and risk_pct > max_risk_trade_pct:
                add("warning", "bot", "TRADE_RISK_LIMIT", f"{bot} open {side} risk {risk_pct:.2f}% > {max_risk_trade_pct:.2f}%", {"risk_pct": risk_pct, "risk_usd": risk_usd, "notional_usd": notional}, bot)
        if missing_stops:
            add("warning", "portfolio", "MISSING_STOP_LOSS", f"{len(missing_stops)} open trades without SL", {"items": missing_stops[:20]})
        total_open_risk_pct = total_open_risk_usd / 100.0 * 100.0
        if max_total_open_risk_pct > 0 and total_open_risk_pct > max_total_open_risk_pct:
            add("critical", "portfolio", "TOTAL_OPEN_RISK_LIMIT", f"Open risk {total_open_risk_pct:.2f}% > {max_total_open_risk_pct:.2f}%", {"risk_usd": total_open_risk_usd, "risk_pct": total_open_risk_pct})
        for asset, exposure in exposures:
            if sf(exposure) > max_asset_exposure:
                add("warning", "asset", "ASSET_EXPOSURE_LIMIT", f"{asset} exposure {sf(exposure):.2f} > {max_asset_exposure:.2f}", {"asset": asset, "exposure": sf(exposure)})
        for p in corr_pairs:
            add("warning", "portfolio", "BOT_CORRELATION_HIGH", f"{p['a']} and {p['b']} correlation {p['correlation']}", p)
        state.update(
            {
                "pnl_24h": round(day_pnl, 4),
                "pnl_7d": round(week_pnl, 4),
                "running_bots": int(running),
                "open_positions": len(open_trade_rows),
                "total_open_risk_usd": round(total_open_risk_usd, 4),
                "total_open_risk_pct": round(total_open_risk_pct, 4),
                "per_trade_risk": per_trade_risk_rows,
                "missing_stop_loss": missing_stops,
                "asset_exposure": [{"asset": a, "exposure_usd": round(sf(e), 4)} for a, e in exposures],
                "high_correlation_pairs": corr_pairs,
            }
        )
    state["risk_mode"] = any(e["severity"] in {"critical", "warning"} for e in events)
    state["kill_switch"] = any(e["severity"] == "critical" for e in events)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False))
    print(json.dumps({"ok": True, "path": str(OUT_FILE), "events": len(events), "kill_switch": state["kill_switch"]}, ensure_ascii=False))
    return state


if __name__ == "__main__":
    run()
