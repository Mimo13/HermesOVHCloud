#!/usr/bin/env python3
"""Common 0-100 opportunity scorer.

The scorer is deliberately deterministic. Bots can use it before opening a
trade, and the orchestrator/dashboard can audit its latest output.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(os.getenv("BTA_ROOT", "/Users/mimo13/bots-trading-autonomos-runtime"))
REGIME_FILE = ROOT / "runtime" / "regime" / "market_regime.json"
ORCH_FILE = ROOT / "runtime" / "orchestrator" / "state.json"
OUT_DIR = ROOT / "runtime" / "opportunity"
OUT_FILE = OUT_DIR / "opportunity_scores.json"


def sf(v: Any, d: float = 0.0) -> float:
    try:
        if v is None or v == "":
            return d
        return float(v)
    except Exception:
        return d


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def score_opportunity(
    *,
    bot_name: str,
    style: str,
    symbol: str,
    allowed_regimes: list[str],
    current_regime: str,
    technical_score: float = 50.0,
    liquidity_score: float = 70.0,
    risk_reward: float = 1.0,
    correlation_penalty: float = 0.0,
    volatility_score: float = 65.0,
    external_score: float = 50.0,
) -> dict[str, Any]:
    normalized = {
        "bull_trend": "bull",
        "bear_trend": "bear",
        "mixed_bull": "bull",
        "range": "sideways",
        "high_volatility": "risk_off",
        "risk_off": "risk_off",
    }.get(current_regime, current_regime)
    regime_points = 25.0 if normalized in allowed_regimes else 4.0
    rr_points = min(15.0, max(0.0, risk_reward / 2.0 * 15.0))
    components = {
        "regime_alignment": regime_points,
        "technical_structure": max(0.0, min(20.0, technical_score / 100.0 * 20.0)),
        "liquidity_spread": max(0.0, min(15.0, liquidity_score / 100.0 * 15.0)),
        "risk_reward": rr_points,
        "correlation": max(0.0, min(10.0, 10.0 - correlation_penalty)),
        "volatility": max(0.0, min(10.0, volatility_score / 100.0 * 10.0)),
        "external_confirmation": max(0.0, min(5.0, external_score / 100.0 * 5.0)),
    }
    total = round(sum(components.values()), 2)
    if total < 55:
        decision = "BLOCK"
    elif total < 70:
        decision = "MIN_SIZE_OR_PAPER"
    elif total < 85:
        decision = "NORMAL_SIZE"
    else:
        decision = "EXPANDED_WITHIN_LIMITS"
    return {
        "bot_name": bot_name,
        "style": style,
        "symbol": symbol,
        "score": total,
        "decision": decision,
        "components": {k: round(v, 2) for k, v in components.items()},
        "regime": current_regime,
        "allowed_regimes": allowed_regimes,
        "reason": "score<55 blocks; 55-70 min/paper; 70-85 normal; >85 expanded within risk limits",
    }


def run() -> dict[str, Any]:
    regime = load_json(REGIME_FILE, {})
    orch = load_json(ORCH_FILE, {})
    current = ((regime.get("overall") or {}).get("regime")) or ((orch.get("regime") or {}).get("regime")) or "unknown"
    bots = orch.get("bots") or []
    items: list[dict[str, Any]] = []
    for b in bots:
        metrics = b.get("metrics") or {}
        wr = sf(metrics.get("win_rate")) * 100.0
        pf = sf(metrics.get("oos_profit_factor"), 1.0)
        dd = sf(metrics.get("max_drawdown_pct"))
        technical = max(0.0, min(100.0, 45.0 + wr * 0.35 + min(20.0, pf * 8.0) - dd * 2.0))
        volatility = 45.0 if current == "risk_off" else 70.0
        items.append(
            score_opportunity(
                bot_name=b.get("name", ""),
                style=b.get("style", ""),
                symbol=(b.get("target_symbol") or b.get("name") or "").upper(),
                allowed_regimes=b.get("target_regimes") or [],
                current_regime=current,
                technical_score=technical,
                liquidity_score=75.0,
                risk_reward=1.0 + max(0.0, min(1.0, pf - 1.0)),
                correlation_penalty=sf(metrics.get("correlation_penalty")),
                volatility_score=volatility,
                external_score=50.0,
            )
        )
    out = {"generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "items": items}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps({"ok": True, "path": str(OUT_FILE), "items": len(items)}, ensure_ascii=False))
    return out


if __name__ == "__main__":
    run()
