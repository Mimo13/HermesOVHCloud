#!/usr/bin/env python3
"""
OUTCOMEIQ_SHADOW — Polymarket Copy Trading Bot
Entry point: Run the dashboard and/or one-shot engine cycle.
"""

import argparse
import json
import sys
from pathlib import Path

VERSION_PATH = Path(__file__).parent / "VERSION"
VERSION = VERSION_PATH.read_text().strip() if VERSION_PATH.exists() else "0.0.0"


def main():
    # ── Version ──
    parser = argparse.ArgumentParser(
        description=f"OUTCOMEIQ SHADOW v{VERSION} — Polymarket Copy Trading Bot",
    )
    parser.add_argument(
        "--mode", choices=["dashboard", "cycle", "info"],
        default="dashboard",
        help="Run mode: dashboard (Streamlit UI), cycle (one-shot engine), info (show stats)",
    )
    parser.add_argument(
        "--config", default="config.json",
        help="Path to config file",
    )
    parser.add_argument(
        "--version", action="store_true",
        help="Show version and exit",
    )
    args = parser.parse_args()

    if args.version:
        print(f"OUTCOMEIQ SHADOW v{VERSION}")
        sys.exit(0)

    config_path = Path(args.config)
    if not config_path.exists():
        print(f"Config not found: {config_path}")
        print("Run from project directory or specify --config")
        sys.exit(1)

    if args.mode == "dashboard":
        _run_dashboard()
    elif args.mode == "cycle":
        _run_cycle(config_path)
    elif args.mode == "info":
        _show_info(config_path)


def _run_dashboard():
    """Launch the Streamlit dashboard."""
    import streamlit as st
    dashboard_path = Path(__file__).parent / "dashboard.py"
    sys.argv = ["streamlit", "run", str(dashboard_path),
                "--server.port", "8000",
                "--server.headless", "true",
                "--browser.gatherUsageStats", "false",
                "--theme.base", "dark"]
    from streamlit.web import cli as stcli
    sys.exit(stcli.main())


def _run_cycle(config_path: Path):
    """Run a single engine cycle and print results."""
    from shadow_engine import ShadowEngine
    import json

    with open(config_path) as f:
        config = json.load(f)

    engine = ShadowEngine(config)
    if engine.kill_switch:
        engine.toggle_kill_switch()

    results = engine.run_cycle()
    for r in results:
        action = r.get("action", "?")
        why = r.get("why", "")
        market = r.get("market_title", "")[:40]
        print(f"[{action:6}] {why[:80]}")
        if market:
            print(f"         Market: {market}")

    # Show wallet status
    wallet = engine.wallet.get_stats()
    print(f"\nWallet: Cash=${wallet['cash']:.2f} "
          f"Open=${wallet['open_value']:.2f} "
          f"Equity=${wallet['total_equity']:.2f}")


def _show_info(config_path: Path):
    """Show current project info and trader stats."""
    import polymarket_api as api

    with open(config_path) as f:
        config = json.load(f)

    traders_list = config.get("traders", [])
    print(f"OUTCOMEIQ SHADOW v{VERSION} — COPY TRADING BOT")
    print(f"{'=' * 50}")
    print(f"Active traders: {len(traders_list)}")
    print(f"Mode:   PAPER")
    for t in traders_list[:5]:
        print(f"  - {t.get('label','?'):25} {t.get('wallet','')[:16]}...  ${t.get('avg_trade_size',0):.2f}  {t.get('direction','')}")
    print()
    print(f"Strategy:")
    strat = config.get("strategy", {})
    for k, v in strat.items():
        print(f"  {k}: {v}")
    print()

    # Fetch latest trades for first trader
    if traders_list:
        first = traders_list[0]
        addr = first["wallet"]
        label = first.get("label", "")
        print(f"Latest trades ({label}):")
        try:
            trades = api.get_trader_trades(addr, limit=5)
            if trades:
                for t in trades[:3]:
                    title = t.get("title", "?")[:50]
                    side = t.get("side", "?")
                    price = t.get("price", "?")
                    size = t.get("size", "?")
                    outcome = t.get("outcome", "?")
                    print(f"  {side:4}  {outcome:4}  ${float(price):.3f}  x{float(size):.1f}  |  {title}")
        except Exception as e:
            print(f"  Error: {e}")
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
