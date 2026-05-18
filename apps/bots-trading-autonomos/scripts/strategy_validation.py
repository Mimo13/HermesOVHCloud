#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import os
import statistics
from datetime import datetime, timezone
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
DB_URL = os.getenv("DATABASE_URL", "postgresql:///bots_dashboard")
REPORT_PATH = ROOT / "runtime" / "strategy" / "validation_report.json"
CONFIG_PATH = ROOT / "orchestrator_config.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def safe_float(v, default: float = 0.0) -> float:
    try:
        if v is None or v == "":
            return default
        return float(v)
    except Exception:
        return default


def load_profiles() -> list[dict]:
    try:
        data = json.loads(CONFIG_PATH.read_text())
        return data.get("bots", [])
    except Exception:
        return []


def drawdown_from_pnls(pnls: list[float]) -> float:
    equity = 0.0
    peak = 0.0
    max_dd = 0.0
    for pnl in pnls:
        equity += pnl
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)
    return max_dd


def max_consecutive_losses(results: list[str]) -> int:
    best = 0
    streak = 0
    for result in results:
        if result == "LOSS":
            streak += 1
            best = max(best, streak)
        else:
            streak = 0
    return best


def load_bot_metrics(conn, bot_name: str, days: int = 30) -> dict:
    rows = conn.execute(
        """
        select ts, coalesce(pnl_usd,0), result
        from trades
        where bot_name=%s
          and result in ('WIN','LOSS','FLAT')
          and ts >= now() - (%s::text || ' day')::interval
        order by ts
        """,
        [bot_name, days],
    ).fetchall()
    status = conn.execute(
        """
        select coalesce(balance_usd,0), coalesce(pnl_day_usd,0), coalesce(pnl_week_usd,0),
               coalesce(tokens_value_usd,0), is_running, mode
        from bot_status where bot_name=%s
        """,
        [bot_name],
    ).fetchone()

    pnls = [safe_float(r[1]) for r in rows]
    results = [r[2] for r in rows]
    wins = [p for p, result in zip(pnls, results) if result == "WIN" and p > 0]
    losses = [abs(p) for p, result in zip(pnls, results) if result == "LOSS" and p < 0]
    closed = len(rows)
    win_count = len(wins)
    loss_count = len(losses)
    flat_count = max(0, closed - win_count - loss_count)
    gross_profit = sum(wins)
    gross_loss = sum(losses)
    win_rate = win_count / max(1, win_count + loss_count)
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else (999.0 if gross_profit > 0 else 0.0)
    avg_win = statistics.fmean(wins) if wins else 0.0
    avg_loss = statistics.fmean(losses) if losses else 0.0
    payoff_ratio = avg_win / avg_loss if avg_loss > 0 else 0.0
    expectancy = statistics.fmean(pnls) if pnls else 0.0
    pnl_30d = sum(pnls)
    recent = rows[-10:]
    recent_pnls = [safe_float(r[1]) for r in recent]
    recent_results = [r[2] for r in recent]
    recent_wins = sum(1 for r in recent_results if r == "WIN")
    recent_losses = sum(1 for r in recent_results if r == "LOSS")
    recent_win_rate = recent_wins / max(1, recent_wins + recent_losses)
    recent_pnl = sum(recent_pnls)
    streak = max_consecutive_losses(results)
    recent_streak = max_consecutive_losses(recent_results)
    dd_abs = drawdown_from_pnls(pnls)
    base = 100.0
    if status:
        base = max(1.0, safe_float(status[0]) - safe_float(status[2]) + safe_float(status[3]))
    dd_pct = dd_abs / max(base, 1.0) * 100.0
    std = statistics.pstdev(pnls) if len(pnls) >= 2 else 0.0
    sharpe_like = (expectancy / std * math.sqrt(len(pnls))) if std > 0 and pnls else 0.0

    return {
        "balance_usd": safe_float(status[0]) if status else 0.0,
        "pnl_24h": safe_float(status[1]) if status else 0.0,
        "pnl_7d": safe_float(status[2]) if status else 0.0,
        "tokens_value_usd": safe_float(status[3]) if status else 0.0,
        "is_running": bool(status[4]) if status else False,
        "mode": status[5] if status else "paper",
        "closed_trades": closed,
        "wins": win_count,
        "losses": loss_count,
        "flats": flat_count,
        "win_rate": round(win_rate, 4),
        "profit_factor": round(profit_factor, 4) if profit_factor < 999 else 999.0,
        "gross_profit": round(gross_profit, 4),
        "gross_loss": round(gross_loss, 4),
        "avg_win_usd": round(avg_win, 4),
        "avg_loss_usd": round(avg_loss, 4),
        "payoff_ratio": round(payoff_ratio, 4),
        "expectancy_usd": round(expectancy, 4),
        "pnl_30d": round(pnl_30d, 4),
        "recent_10_pnl": round(recent_pnl, 4),
        "recent_10_win_rate": round(recent_win_rate, 4),
        "max_loss_streak": streak,
        "recent_loss_streak": recent_streak,
        "max_drawdown_abs": round(dd_abs, 4),
        "max_drawdown_pct": round(dd_pct, 4),
        "sharpe_like": round(sharpe_like, 4),
    }


def score_metrics(metrics: dict) -> float:
    score = 50.0
    score += clamp((metrics["win_rate"] - 0.50) * 80.0, -20.0, 20.0)
    score += clamp((metrics["profit_factor"] - 1.0) * 25.0, -20.0, 25.0)
    score += clamp(metrics["expectancy_usd"] * 20.0, -12.0, 12.0)
    score += clamp(metrics["pnl_7d"] * 0.35, -15.0, 15.0)
    score += clamp(metrics["recent_10_pnl"] * 0.8, -10.0, 10.0)
    score -= min(18.0, metrics["max_loss_streak"] * 4.0)
    score -= min(12.0, metrics["max_drawdown_pct"] * 1.5)
    if metrics["closed_trades"] < 12:
        score -= 10.0
    elif metrics["closed_trades"] < 25:
        score -= 4.0
    return round(clamp(score, 0.0, 100.0), 2)


def gate_status(metrics: dict) -> tuple[str, list[str]]:
    reasons: list[str] = []
    status = "PASS"
    if metrics["closed_trades"] < 12:
        status = "WATCH"
        reasons.append("LOW_SAMPLE")
    if metrics["profit_factor"] < 1.0 and metrics["expectancy_usd"] <= 0:
        status = "FAIL"
        reasons.append("NEGATIVE_EXPECTANCY")
    elif metrics["profit_factor"] < 1.08:
        status = "WATCH" if status != "FAIL" else status
        reasons.append("WEAK_PROFIT_FACTOR")
    if metrics["recent_loss_streak"] >= 4:
        status = "FAIL"
        reasons.append("RECENT_LOSS_STREAK")
    elif metrics["max_loss_streak"] >= 3:
        status = "WATCH" if status != "FAIL" else status
        reasons.append("LOSS_STREAK")
    if metrics["recent_10_win_rate"] < 0.40 and metrics["recent_10_pnl"] < 0:
        status = "FAIL"
        reasons.append("RECENT_DEGRADATION")
    elif metrics["recent_10_win_rate"] < 0.50:
        status = "WATCH" if status != "FAIL" else status
        reasons.append("RECENT_WR_SOFT")
    if metrics["pnl_7d"] < 0 and metrics["pnl_30d"] < 0:
        status = "FAIL"
        reasons.append("NEGATIVE_7D_30D")
    elif metrics["pnl_7d"] < 0:
        status = "WATCH" if status != "FAIL" else status
        reasons.append("NEGATIVE_7D")
    if metrics["max_drawdown_pct"] >= 6.0:
        status = "FAIL"
        reasons.append("DRAWDOWN_HIGH")
    elif metrics["max_drawdown_pct"] >= 3.0:
        status = "WATCH" if status != "FAIL" else status
        reasons.append("DRAWDOWN_ELEVATED")
    if metrics["profit_factor"] >= 1.2 and metrics["expectancy_usd"] > 0 and metrics["recent_10_pnl"] >= 0 and metrics["closed_trades"] >= 20:
        reasons.append("PROMOTION_READY")
    return status, reasons


def build_recommendations(profile: dict, metrics: dict, gate: str, reasons: list[str]) -> list[dict]:
    style = profile.get("style", "unknown")
    recs: list[dict] = []
    if "LOW_SAMPLE" in reasons:
        recs.append({
            "type": "data",
            "priority": "medium",
            "action": "No tocar parámetros todavía; reunir al menos 20-25 trades cerrados antes de promover.",
            "applicable": False,
        })
    if gate == "FAIL":
        recs.append({
            "type": "risk",
            "priority": "high",
            "action": "Mantener en sandbox o pausar promoción. Reducir riesgo un 10-20% hasta recuperar expectancy positiva.",
            "applicable": True,
            "patch": {"risk": "-10% a -20% paper-only"},
        })
    if "RECENT_DEGRADATION" in reasons or "LOSS_STREAK" in reasons:
        recs.append({
            "type": "filter",
            "priority": "high",
            "action": "Endurecer filtro de entrada y limitar frecuencia. Evitar nuevas entradas hasta confirmar recuperación en los próximos 10 trades.",
            "applicable": True,
            "patch": {"max_trades_per_day": "-1", "entry_filter": "tighten"},
        })
    if style in {"pullback_trend", "structure_trend", "pattern_breakout", "regime_pullback", "breakout"} and (metrics["win_rate"] < 0.55 or metrics["pnl_7d"] < 0):
        recs.append({
            "type": "trend_filter",
            "priority": "medium",
            "action": "Exigir alineación 4H y filtro ADX/ATR antes de ejecutar. Priorizar menos trades y mejor contexto.",
            "applicable": True,
            "patch": {"higher_tf_alignment": True, "adx_filter": "enable_or_raise"},
        })
    if style == "grid" and (metrics["pnl_7d"] < 0 or metrics["profit_factor"] < 1.05):
        recs.append({
            "type": "grid",
            "priority": "medium",
            "action": "Ampliar separación del grid y bloquear operativa cuando el régimen 4H sea trend/risk_off.",
            "applicable": True,
            "patch": {"grid_spacing_atr": "+0.25", "htf_trend_block": True},
        })
    if "PROMOTION_READY" in reasons:
        recs.append({
            "type": "scale",
            "priority": "low",
            "action": "A/B test de escalado +5% paper-only. No promover sin mantener profit factor y recent pnl positivo.",
            "applicable": True,
            "patch": {"risk": "+5% paper-only"},
        })
    if not recs:
        recs.append({
            "type": "hold",
            "priority": "low",
            "action": "Mantener configuración actual y seguir monitorización.",
            "applicable": False,
        })
    return recs


def build_report() -> dict:
    profiles = load_profiles()
    by_name = {p["name"]: p for p in profiles if p.get("name")}
    report_items = []
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        conn.execute((ROOT / "sql" / "schema.sql").read_text())
        if not by_name:
            rows = conn.execute("select bot_name from bot_status where mode <> 'archived' order by bot_name").fetchall()
            by_name = {r[0]: {"name": r[0], "label": r[0], "style": "unknown"} for r in rows}
        for bot_name, profile in by_name.items():
            metrics = load_bot_metrics(conn, bot_name)
            if metrics["mode"] == "archived":
                continue
            score = score_metrics(metrics)
            gate, reasons = gate_status(metrics)
            recs = build_recommendations(profile, metrics, gate, reasons)
            confidence = round(clamp(0.35 + min(metrics["closed_trades"], 40) / 80.0, 0.35, 0.85), 2)
            summary = (
                f"{profile.get('label', bot_name)}: gate={gate}, score={score}, "
                f"wr={metrics['win_rate']*100:.1f}%, pf={metrics['profit_factor']:.2f}, "
                f"exp={metrics['expectancy_usd']:.3f}, pnl7d={metrics['pnl_7d']:.2f}, trades={metrics['closed_trades']}"
            )
            conn.execute(
                """
                insert into strategy_recommendations(bot_name, summary, recommendations, confidence)
                values (%s,%s,%s::jsonb,%s)
                """,
                [bot_name, summary, json.dumps(recs), confidence],
            )
            report_items.append({
                "bot_name": bot_name,
                "label": profile.get("label", bot_name),
                "style": profile.get("style", "unknown"),
                "test_candidate": bool(profile.get("test_candidate")),
                "gate": gate,
                "score": score,
                "reason_codes": reasons,
                "confidence": confidence,
                "metrics": metrics,
                "recommendations": recs,
                "summary": summary,
            })
    report_items.sort(key=lambda item: (item["gate"] == "PASS", item["score"]), reverse=True)
    out = {"ts": utc_now(), "items": report_items}
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    return out


def main():
    print(json.dumps(build_report(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
