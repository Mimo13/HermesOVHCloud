#!/usr/bin/env python3
"""Minimal Quant Strategy Incubator registry evaluator."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(os.getenv("BTA_ROOT", "/Users/mimo13/bots-trading-autonomos-runtime"))
REGISTRY = ROOT / "strategies" / "strategy_registry.json"
VALIDATION = ROOT / "runtime" / "validation" / "bot_validation_report.json"
OUT_DIR = ROOT / "runtime" / "strategy"
OUT_FILE = OUT_DIR / "incubator_report.json"


def sf(v: Any, d: float = 0.0) -> float:
    try:
        if v is None or v == "":
            return d
        return float(v)
    except Exception:
        return d


def load(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def main() -> None:
    registry = load(REGISTRY, {"strategies": []})
    validation = load(VALIDATION, {"items": []})
    vmap = {i.get("bot_name"): i for i in validation.get("items", [])}
    gate = registry.get("promotion_gate") or {
        "min_oos_trades": 30,
        "min_profit_factor": 1.20,
        "max_drawdown_pct": 6.0,
        "min_stability_score": 60.0,
    }
    items = []
    for s in registry.get("strategies", []):
        bot = s.get("bot_name") or s.get("id")
        v = vmap.get(bot, {})
        promotion_gate = (
            sf(v.get("oos_trades")) >= sf(gate.get("min_oos_trades"), 30)
            and sf(v.get("oos_profit_factor")) >= sf(gate.get("min_profit_factor"), 1.2)
            and sf(v.get("oos_max_drawdown_pct"), 99) <= sf(gate.get("max_drawdown_pct"), 6)
            and sf(v.get("stability_score")) >= sf(gate.get("min_stability_score"), 60)
        )
        status = "PROMOTION_READY" if promotion_gate else ("SANDBOX" if s.get("state") in {"sandbox", "shadow"} else s.get("state", "idea"))
        items.append({"id": s.get("id"), "bot_name": bot, "name": s.get("name"), "state": status, "promotion_gate": promotion_gate, "validation": v})
    out = {"generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "promotion_gate": gate, "items": items}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(json.dumps({"ok": True, "path": str(OUT_FILE), "items": len(items)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
