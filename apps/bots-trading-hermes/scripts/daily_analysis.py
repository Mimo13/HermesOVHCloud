#!/usr/bin/env python3
"""
Daily Copy-Trading Analysis Generator.
- Reads market analysis files from /analisis/ that haven't been processed
- Combines with our engine data (decision_log, wallet)
- Generates a comprehensive daily report
- Saves to the project analysis folder
"""

import csv
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# ── Paths ──
PROJECT = Path("/Volumes/Almacen/Desarrollo/bots-trading-hermes")
ANALISIS_DIR = Path("/Users/mimo13/bots-trading-autonomos-runtime/analisis")
TRACKING_FILE = PROJECT / "data" / "read_analyses.json"
DATA_DIR = PROJECT / "data"
OUTPUT_DIR = PROJECT / "analisis"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(PROJECT))
import polymarket_api as api


def load_tracking() -> set:
    """Load set of already-read analysis filenames."""
    if TRACKING_FILE.exists():
        try:
            with open(TRACKING_FILE) as f:
                return set(json.load(f))
        except (json.JSONDecodeError, KeyError):
            pass
    return set()


def save_tracking(read_files: set):
    """Save tracking of read files."""
    TRACKING_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(TRACKING_FILE, "w") as f:
        json.dump(sorted(read_files), f, indent=2)


def find_new_analyses(read_files: set) -> list[dict]:
    """Find analysis files in ANALISIS_DIR that haven't been read yet."""
    new = []
    if not ANALISIS_DIR.exists():
        return new
    for f in sorted(ANALISIS_DIR.iterdir()):
        if not f.is_file() or not f.name.endswith(".md"):
            continue
        if f.name in read_files:
            continue
        # Skip README, backtesting (weekly, not daily)
        if f.name in ("README.md",):
            continue
        try:
            content = f.read_text(encoding="utf-8", errors="replace")
            new.append({
                "filename": f.name,
                "path": str(f),
                "size": f.stat().st_size,
                "content": content[:5000],  # Truncate for context
                "full_content": content,
            })
        except Exception as e:
            print(f"  ⚠ Error reading {f.name}: {e}")
    return new


def get_engine_stats() -> dict:
    """Get stats from our copy-trading engine."""
    stats = {"wallet": {}, "decisions": [], "positions": [], "traders": {}}

    # Wallet
    wallet_file = DATA_DIR / "wallet.json"
    if wallet_file.exists():
        try:
            with open(wallet_file) as f:
                w = json.load(f)
            stats["wallet"] = w
            open_pos = [p for p in w.get("positions", []) if p.get("status") == "open"]
            closed = w.get("trade_history", [])
            stats["positions"] = open_pos
            stats["closed_trades"] = closed
            total_in = w.get("initial_balance", 200)
            pnl = w.get("cash", total_in) + sum(p.get("size", 0) for p in open_pos) - total_in
            stats["pnl"] = round(pnl, 2)
            stats["roi"] = round(pnl / total_in * 100, 2) if total_in else 0
        except Exception as e:
            stats["wallet_error"] = str(e)

    # Decision log
    log_file = DATA_DIR / "decision_log.csv"
    if log_file.exists():
        try:
            with open(log_file) as f:
                reader = csv.DictReader(f)
                all_decisions = list(reader)

            # Today's decisions
            today = datetime.now(timezone.utc).strftime("%H:%M:%S")
            # Group by trader
            traders = {}
            for d in all_decisions:
                label = d.get("trader_label", "unknown")
                if label not in traders:
                    traders[label] = {"copy": 0, "skip": 0, "resolved": 0, "won": 0, "lost": 0}
                act = d.get("action", "")
                if act == "COPY":
                    traders[label]["copy"] += 1
                elif act == "SKIP":
                    traders[label]["skip"] += 1
                elif act == "RESOLVED":
                    traders[label]["resolved"] += 1
                    outcome = d.get("trader_outcome", "")
                    if outcome == "WON":
                        traders[label]["won"] += 1
                    elif outcome == "LOST":
                        traders[label]["lost"] += 1

            stats["decisions"] = all_decisions
            stats["traders"] = traders
            stats["total_decisions"] = len(all_decisions)
            stats["total_copy"] = sum(t["copy"] for t in traders.values())
            stats["total_skip"] = sum(t["skip"] for t in traders.values())
            stats["total_resolved"] = sum(t["resolved"] for t in traders.values())
        except Exception as e:
            stats["log_error"] = str(e)

    return stats


def extract_sentiment_from_analysis(content: str) -> dict:
    """Extract market sentiment from analysis content."""
    sentiment = {
        "overall": "neutral",
        "btc_trend": "unknown",
        "key_events": [],
        "risk_level": "medium",
    }

    # Look for sentiment indicators
    low = content.lower()

    # Overall market sentiment
    if any(w in low for w in ["bearish", "bajista", "miedo", "fear", "risk-off"]):
        sentiment["overall"] = "bearish"
    elif any(w in low for w in ["bullish", "alcista", "optimism", "optimista"]):
        sentiment["overall"] = "bullish"

    # BTC trend
    for m in re.finditer(r'btc[^a-z]*?\$?(\d[\d,.]*k?)', low):
        sentiment["btc_trend"] = m.group(0)[:30]

    # Risk level
    if any(w in low for w in ["critical", "alto riesgo", "high risk"]):
        sentiment["risk_level"] = "high"
    elif any(w in low for w in ["cauteloso", "cautious", "moderate"]):
        sentiment["risk_level"] = "medium"
    elif any(w in low for w in ["favorable", "low risk", "bajo riesgo"]):
        sentiment["risk_level"] = "low"

    # Key events
    events = []
    for line in content.split("\n"):
        if any(w in line.lower() for w in ["clarity act", "fed", "warsh", "cpi", "trump", "inflación", "rate cut"]):
            events.append(line.strip()[:100])
    sentiment["key_events"] = events[:5]

    return sentiment


def generate_report(stats: dict, new_analyses: list[dict]) -> str:
    """Generate the daily copy-trading analysis report."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = []

    lines.append(f"# 📊 Copy-Trading Daily Analysis — {today}")
    lines.append("")
    lines.append(f"_Generated by Hermes Agent | OUTCOMEIQ SHADOW_")
    lines.append("")
    lines.append("---")
    lines.append("")

    # ── Portfolio Overview ──
    lines.append("## 💼 Portfolio Overview")
    lines.append("")
    w = stats.get("wallet", {})
    cash = w.get("cash", 0)
    init = w.get("initial_balance", 200)
    positions = stats.get("positions", [])
    open_val = sum(p.get("size", 0) for p in positions)
    equity = cash + open_val
    pnl = stats.get("pnl", 0)
    roi = stats.get("roi", 0)

    lines.append(f"| Metric | Value |")
    lines.append(f"|--------|-------|")
    lines.append(f"| **Initial Balance** | ${init:.2f} |")
    lines.append(f"| **Cash** | ${cash:.2f} |")
    lines.append(f"| **Open Positions** | ${open_val:.2f} ({len(positions)} trades) |")
    lines.append(f"| **Total Equity** | ${equity:.2f} |")
    lines.append(f"| **Realized P&L** | ${stats.get('pnl', 0):.2f} |")
    lines.append(f"| **ROI** | {roi:+.2f}% |")
    lines.append("")

    # ── Trader Performance ──
    lines.append("## 🎯 Trader Performance")
    lines.append("")
    traders = stats.get("traders", {})
    if traders:
        lines.append("| Trader | COPY | SKIP | Resolved | Won | Lost | Win Rate |")
        lines.append("|--------|------|------|----------|-----|------|----------|")
        for label, t in sorted(traders.items()):
            resolved = t.get("resolved", 0)
            won = t.get("won", 0)
            win_rate = f"{won/resolved*100:.0f}%" if resolved > 0 else "N/A"
            lines.append(f"| {label[:25]} | {t['copy']} | {t['skip']} | {resolved} | {won} | {t.get('lost',0)} | {win_rate} |")
    else:
        lines.append("No trader activity recorded yet.")
    lines.append("")

    # ── Today's Decisions Summary ──
    lines.append("## 📝 Decision Log Summary")
    lines.append("")
    total_decisions = stats.get("total_decisions", 0)
    total_copy = stats.get("total_copy", 0)
    total_skip = stats.get("total_skip", 0)
    total_resolved = stats.get("total_resolved", 0)
    lines.append(f"- **Total decisions logged:** {total_decisions}")
    lines.append(f"- **Trades copied:** {total_copy}")
    lines.append(f"- **Trades skipped:** {total_skip}")
    lines.append(f"- **Markets resolved:** {total_resolved}")
    lines.append(f"- **Capital deployed:** ${open_val:.2f}")
    lines.append("")

    # ── Open Positions ──
    if positions:
        lines.append("## 📌 Open Positions")
        lines.append("")
        lines.append("| Market | Source | Side | Entry | Size |")
        lines.append("|--------|--------|------|-------|------|")
        for p in positions:
            title = p.get("market_title", "?")[:35]
            src = p.get("trader_label", "?")[:15]
            side = p.get("side", "?")
            entry = p.get("entry_price", 0)
            sz = p.get("size", 0)
            lines.append(f"| {title} | {src} | {side} | {entry:.3f} | ${sz:.0f} |")
        lines.append("")

    # ── Market Context (from analysis files) ──
    lines.append("## 🌍 Market Context")
    lines.append("")
    if new_analyses:
        for na in new_analyses:
            sentiment = extract_sentiment_from_analysis(na["full_content"])
            lines.append(f"### 📄 {na['filename']}")
            lines.append(f"")
            lines.append(f"- **Market Sentiment:** {sentiment['overall'].upper()}")
            lines.append(f"- **BTC Context:** {sentiment['btc_trend']}")
            lines.append(f"- **Risk Level:** {sentiment['risk_level']}")
            if sentiment["key_events"]:
                lines.append(f"- **Key Events:**")
                for ev in sentiment["key_events"]:
                    lines.append(f"  - {ev}")
            lines.append("")
            # Include relevant snippets
            lines.append("**Key insights:**")
            content = na["full_content"]
            # Extract summary/recommendation sections
            for section_title in ["Recomendaciones", "Conclusión", "Resumen Ejecutivo",
                                  "Recomendation", "Conclusion", "Executive Summary"]:
                idx = content.find(section_title)
                if idx >= 0:
                    snippet = content[idx:idx+500].strip()
                    lines.append(f"```")
                    lines.append(snippet)
                    lines.append(f"```")
                    lines.append("")
                    break
    else:
        lines.append("No new market analysis files found today.")
        lines.append("")

    # ── Recommendation ──
    lines.append("## 💡 Recommendation")
    lines.append("")
    lines.append("### Portfolio Status")
    if roi > 0:
        lines.append(f"🟢 **Positive ROI ({roi:+.2f}%)** — Strategy is working.")
    elif roi == 0:
        lines.append(f"🟡 **Break-even** — No realized P&L yet. Continue monitoring.")
    else:
        lines.append(f"🔴 **Negative ROI ({roi:+.2f}%)** — Review strategy.")
    lines.append("")

    # Risk level from analysis
    market_risk = "medium"
    if new_analyses:
        sents = [extract_sentiment_from_analysis(na["full_content"]) for na in new_analyses]
        if any(s["risk_level"] == "high" for s in sents):
            market_risk = "high"
        elif all(s["risk_level"] == "low" for s in sents):
            market_risk = "low"

    lines.append("### Copy-Trading Actions")
    if market_risk == "high":
        lines.append("⚠️ **High market risk detected.** Consider:")
        lines.append("- Reducing default bet size")
        lines.append("- Pausing traders with negative win rate")
        lines.append("- Tightening MIN LEADER SIZE filter")
    elif market_risk == "low":
        lines.append("✅ **Favorable market conditions.** Consider:")
        lines.append("- Maintaining or slightly increasing bet sizes")
        lines.append("- Letting all traders run at full capacity")
    else:
        lines.append("📊 **Neutral market conditions.** Default strategy active:")
        lines.append("- Standard bet sizing")
        lines.append("- All 5 traders enabled")
        lines.append("- Default filters applied")

    lines.append("")
    lines.append("### Per-Trader Assessment")
    for label, t in sorted(traders.items()):
        resolved = t.get("resolved", 0)
        won = t.get("won", 0)
        if resolved > 0:
            wr = won / resolved
            if wr >= 0.6:
                lines.append(f"  🟢 **{label[:20]}** — {won}/{resolved} won ({wr:.0f}%) — Keep active")
            elif wr >= 0.4:
                lines.append(f"  🟡 **{label[:20]}** — {won}/{resolved} won ({wr:.0f}%) — Monitor closely")
            else:
                lines.append(f"  🔴 **{label[:20]}** — {won}/{resolved} won ({wr:.0f}%) — Consider pausing")
        else:
            lines.append(f"  ⚪ **{label[:20]}** — No resolved trades yet — Gathering data")

    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"_Analyses read: {len(new_analyses)} new file(s)_")
    lines.append(f"_Portfolio: ${equity:.2f} / ${init:.2f} initial ({roi:+.2f}%)_")

    return "\n".join(lines)


def main():
    print("=" * 60)
    print(f"  OUTCOMEIQ SHADOW — Daily Copy-Trading Analysis")
    print(f"  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 60)
    print()

    # ── Step 1: Find new analyses ──
    print("📖 Checking for unread analysis files...")
    read_files = load_tracking()
    new_analyses = find_new_analyses(read_files)
    print(f"   Already read: {len(read_files)} files")
    print(f"   New: {len(new_analyses)} files")
    for na in new_analyses:
        print(f"     - {na['filename']} ({na['size']} bytes)")

    # ── Step 2: Get engine stats ──
    print()
    print("🔧 Reading copy-trading engine data...")
    stats = get_engine_stats()
    print(f"   Decisions: {stats.get('total_decisions', 0)}")
    print(f"   Copies: {stats.get('total_copy', 0)}")
    print(f"   Active traders: {len(stats.get('traders', {}))}")
    print(f"   P&L: ${stats.get('pnl', 0):.2f}")

    # ── Step 3: Generate report ──
    print()
    print("📝 Generating daily analysis report...")
    report = generate_report(stats, new_analyses)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    output_file = OUTPUT_DIR / f"copy-trading_daily_{today}.md"
    output_file.write_text(report, encoding="utf-8")
    print(f"   Saved: {output_file}")

    # Also save to shared analysis folder for cross-bot visibility
    shared_file = ANALISIS_DIR / f"copy-trading_daily_{today}.md"
    try:
        shared_file.write_text(report, encoding="utf-8")
        print(f"   Shared: {shared_file}")
    except Exception as e:
        print(f"   ⚠ Could not save to shared folder: {e}")

    # ── Step 4: Mark as read ──
    for na in new_analyses:
        read_files.add(na["filename"])
    save_tracking(read_files)
    print(f"   Marked {len(new_analyses)} files as read")

    print()
    print("✅ Analysis complete!")
    print(f"   Report: {output_file}")
    print(f"   Total read files tracked: {len(read_files)}")


if __name__ == "__main__":
    main()
