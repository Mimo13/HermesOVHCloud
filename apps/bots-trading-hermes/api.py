#!/usr/bin/env python3
"""
OUTCOMEIQ SHADOW — REST API Server v2.1.1
Serves engine data as JSON for external frontends.
Runs on port 8001. CORS enabled.

Uses the SAME ShadowEngine and PaperWallet as the dashboard,
so all data is identical.

Usage:
  /opt/homebrew/bin/python3.11 /Volumes/Almacen/Desarrollo/bots-trading-hermes/api.py [port]

Endpoints:
  GET /api              - Lista de endpoints disponibles
  GET /api/summary      - Summary completo (todo en uno) — same data as dashboard
  GET /api/wallet       - Estado de la wallet paper (same as dashboard WALLET panel)
  GET /api/positions    - Posiciones abiertas
  GET /api/orders       - Historial de ordenes cerradas
  GET /api/decisions?limit=N - Decision log
  GET /api/traders      - Performance por trader (same data as dashboard)
  GET /api/status       - Estado del engine (same as dashboard STATUS panel)
  GET /api/config       - Configuracion actual
"""

import json, csv, os, sys, time
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs

PROJECT_DIR = Path(os.getenv("HERMES_BOT_PROJECT_DIR", Path(__file__).resolve().parent))
DATA_DIR = Path(os.getenv("HERMES_BOT_DATA_DIR", str(PROJECT_DIR / "data")))
CONFIG_FILE = Path(os.getenv("HERMES_BOT_CONFIG_PATH", str(PROJECT_DIR / "config.json")))
VERSION_FILE = PROJECT_DIR / "VERSION"
VERSION = VERSION_FILE.read_text().strip() if VERSION_FILE.exists() else "0.0.0"

# ── Import the real engine & wallet (same as dashboard) ──
sys.path.insert(0, str(PROJECT_DIR))
from shadow_engine import ShadowEngine, DecisionLogger
from paper_wallet import PaperWallet


def load_config():
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text())
        except:
            pass
    return {"traders": [], "strategy": {}, "initial_balance": 200, "data_dir": "data"}


# ── Singleton engine (same instance logic as dashboard) ──
_config = load_config()
_engine = ShadowEngine(_config)


def get_engine() -> ShadowEngine:
    """Get the shared engine instance (same one the dashboard uses via session_state)."""
    return _engine


def compute_trader_stats_from_log():
    """Compute trader stats from decision log — same logic as before."""
    log_file = DATA_DIR / "decision_log.csv"
    if not log_file.exists():
        return {}
    try:
        with open(log_file) as f:
            rows = list(csv.DictReader(f))
    except:
        return {}

    traders = {}
    for d in rows:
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
            if d.get("trader_outcome") == "WON":
                traders[label]["won"] += 1
            elif d.get("trader_outcome") == "LOST":
                traders[label]["lost"] += 1
    return traders


def get_traders_data():
    """
    Build trader list with stats — combines config data with decision log stats.
    This matches what the dashboard shows in the TRADERS panel + STATUS.
    """
    stats = compute_trader_stats_from_log()
    result = []
    for tc in _config.get("traders", []):
        label = tc.get("label", "unknown")
        t = stats.get(label, {"copy": 0, "skip": 0, "resolved": 0, "won": 0, "lost": 0})
        wr = round(t["won"] / t["resolved"] * 100, 1) if t["resolved"] > 0 else None
        result.append({
            "label": label,
            "wallet": tc.get("wallet", "")[:16] + "...",
            "avg_trade_size": tc.get("avg_trade_size", 0),
            "direction": tc.get("direction", ""),
            "enabled": tc.get("enabled", True),
            "copies": t["copy"],
            "skips": t["skip"],
            "resolved": t["resolved"],
            "won": t["won"],
            "lost": t["lost"],
            "win_rate": wr,
        })
    return result


def get_wallet_data():
    """
    Get wallet stats using the SAME PaperWallet.get_stats() as the dashboard.
    Dashboard code: ws = eng.wallet.get_stats()
    Returns: cash, open_value, total_equity, realized_pnl, initial_balance,
             open_positions_count, total_trades, overexposed, mode
    """
    ws = _engine.wallet.get_stats()
    return ws


def get_portfolio():
    """
    Portfolio summary — combines wallet stats with computed P&L.
    Matches dashboard WALLET + P&L panels.
    """
    ws = get_wallet_data()
    init = ws.get("initial_balance", 200)
    equity = ws.get("total_equity", 0)
    pnl = equity - init
    roi = round(pnl / init * 100, 2) if init > 0 else 0
    return {
        "initial_balance": init,
        "cash": ws.get("cash", 0),
        "open_value": ws.get("open_value", 0),
        "equity": equity,
        "realized_pnl": ws.get("realized_pnl", 0),
        "unrealized_pnl": round(pnl - ws.get("realized_pnl", 0), 2),
        "pnl": round(pnl, 2),
        "roi": roi,
        "open_positions_count": ws.get("open_positions_count", 0),
        "total_trades": ws.get("total_trades", 0),
        "overexposed": ws.get("overexposed", 0),
        "mode": ws.get("mode", "PAPER"),
    }


def get_decision_log(limit=100):
    """Get recent decision log entries."""
    log_file = DATA_DIR / "decision_log.csv"
    if not log_file.exists():
        return [], 0
    try:
        with open(log_file) as f:
            rows = list(csv.DictReader(f))
        total = len(rows)
        return rows[-limit:][::-1], total
    except:
        return [], 0


def get_open_positions():
    """Get open positions — same as dashboard OPEN panel."""
    return _engine.wallet.get_open_positions()


def get_trade_history(limit=20):
    """Get closed trade history — same data as dashboard."""
    return _engine.wallet.get_recent_trades(limit=limit)


def get_engine_status():
    """
    Engine status — same data as dashboard STATUS panel.
    Uses _engine.get_agent_status() directly.
    """
    st = _engine.get_agent_status()
    # Add cycle_count from engine state
    st["cycle_count"] = _engine.cycle_count
    st["kill_switch"] = _engine.kill_switch
    return st


class Handler(BaseHTTPRequestHandler):
    def _json(self, data, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.end_headers()
        self.wfile.write(json.dumps(data, indent=2, default=str).encode())

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path.rstrip("/")
        routes = {
            "/api": self.root,
            "/api/summary": self.summary,
            "/api/wallet": self.wallet,
            "/api/positions": self.positions,
            "/api/orders": self.orders,
            "/api/decisions": self.decisions,
            "/api/traders": self.traders,
            "/api/status": self.status,
            "/api/config": self.config_endpoint,
            "/api/traders-hub/summary": self.traders_hub_summary,
            "/api/market/snapshot": self.market_snapshot,
            "/api/market/signal": self.market_signal,
            "/api/market/indicators": self.market_indicators,
            "/api/market/backtest": self.market_backtest,
            "/api/market/context": self.market_context,
        }
        h = routes.get(path)
        if h:
            h()
        else:
            self._json({"error": f"Not found: {path}"}, 404)

    def root(self):
        self._json({
            "name": "OUTCOMEIQ SHADOW API",
            "version": VERSION,
            "endpoints": {
                "/api": "help",
                "/api/summary": "todo en uno — same data as dashboard",
                "/api/wallet": "wallet paper — same as dashboard WALLET panel",
                "/api/positions": "posiciones abiertas — same as dashboard OPEN panel",
                "/api/orders": "ordenes cerradas — trade history",
                "/api/decisions?limit=N": "log de decisiones — same as dashboard LOG",
                "/api/traders": "stats por trader — same as dashboard TRADERS panel",
                "/api/status": "estado del engine — same as dashboard STATUS panel",
                "/api/config": "configuracion",
            }
        })

    def summary(self):
        """
        Full summary — combines ALL data sources to match the dashboard.
        Any app consuming this will see identical numbers.

        All percentage values are returned as raw decimals (e.g. -0.214 for -21.4%)
        so the frontend can format them. _pct suffix = already multiplied by 100.
        """
        pf = get_portfolio()
        ws = get_wallet_data()
        st = get_engine_status()
        td = get_traders_data()
        positions = get_open_positions()
        recent_decisions, total_decisions = get_decision_log(limit=20)
        trade_history = get_trade_history(limit=5)

        # Build flat trader list with both raw and pct win rates
        traders_flat = []
        for t in td:
            wr = t.get("win_rate")
            traders_flat.append({
                "label": t["label"],
                "wallet": t["wallet"],
                "avg_trade_size": t["avg_trade_size"],
                "direction": t["direction"],
                "enabled": t["enabled"],
                "copies": t["copies"],
                "skips": t["skips"],
                "resolved": t["resolved"],
                "won": t["won"],
                "lost": t["lost"],
                "win_rate": wr,           # e.g. 21.4 (percentage)
                "win_rate_raw": (wr / 100.0) if wr is not None else None,  # e.g. 0.214
            })

        self._json({
            "version": VERSION,
            "status": {
                "cycle": st.get("cycle_count", 0),
                "kill_switch": bool(st.get("kill_switch", True)),
                "running": bool(st.get("running", False)),
                "runtime": st.get("runtime", "0s"),
                "active_traders": st.get("active_traders", 0),
                "last_check": st.get("last_check", "never"),
                "phase": st.get("phase", "IDLE"),
            },
            "portfolio": {
                "initial_balance": pf["initial_balance"],
                "cash": pf["cash"],
                "open_value": pf["open_value"],
                "equity": pf["equity"],
                "realized_pnl": pf["realized_pnl"],
                "unrealized_pnl": pf.get("unrealized_pnl", 0),
                "pnl": pf["pnl"],
                "roi": pf["roi"],            # e.g. -21.4 (percentage)
                "roi_raw": pf["roi"] / 100.0 if pf["roi"] is not None else 0,  # e.g. -0.214
                "open_positions_count": pf["open_positions_count"],
                "total_trades": pf["total_trades"],
                "overexposed": pf.get("overexposed", 0),
                "mode": pf.get("mode", "PAPER"),
            },
            "wallet": ws,
            "traders": traders_flat,
            "positions": positions[:10],
            "positions_count": len(positions),
            "recent_decisions": recent_decisions,
            "decisions_count": total_decisions,
            "recent_trades": trade_history,
            "strategy": _config.get("strategy", {}),
            "updated": datetime.now(timezone.utc).isoformat(),
        })

    def wallet(self):
        """Wallet stats — identical to dashboard WALLET panel."""
        self._json(get_wallet_data())

    def positions(self):
        """Open positions — identical to dashboard OPEN panel."""
        pos = get_open_positions()
        self._json({"count": len(pos), "positions": pos})

    def orders(self):
        """Closed trade history."""
        history = get_trade_history(limit=50)
        self._json({"count": len(history), "orders": history})

    def decisions(self):
        """Decision log — identical to dashboard DECISION LOG panel."""
        qs = parse_qs(urlparse(self.path).query)
        limit = min(int(qs.get("limit", [100])[0]), 1000)
        decisions, total = get_decision_log(limit)
        self._json({"total": total, "count": len(decisions), "decisions": decisions})

    def traders(self):
        """Trader stats — identical to dashboard TRADERS panel."""
        self._json({"traders": get_traders_data()})

    def status(self):
        """Engine status — identical to dashboard STATUS panel."""
        self._json(get_engine_status())

    def config_endpoint(self):
        self._json(_config)

    def traders_hub_summary(self):
        """
        Endpoint for the Traders Hub frontend page.
        Returns data in the format expected by the frontend's TradersHubPage component.

        IMPORTANT: The frontend's pct() function does (value * 100).toLocaleString() + '%'
        so we must return RAW decimal values (e.g. 0.214 for 21.4%), NOT pre-multiplied.
        Same for roi: frontend expects raw (e.g. -0.214 for -21.4%).
        """
        pf = get_portfolio()
        st = get_engine_status()
        td = get_traders_data()
        positions = get_open_positions()
        recent_decisions, _ = get_decision_log(limit=20)

        # Convert traders: win_rate must be RAW decimal (frontend multiplies by 100)
        traders_out = []
        for t in td:
            wr = t.get("win_rate")
            traders_out.append({
                "label": t["label"],
                "wallet": t["wallet"],
                "avg_trade_size": t["avg_trade_size"],
                "direction": t["direction"],
                "enabled": t["enabled"],
                "copies": t["copies"],
                "skips": t["skips"],
                "resolved": t["resolved"],
                "won": t["won"],
                "lost": t["lost"],
                "win_rate": (wr / 100.0) if wr is not None else None,  # raw decimal
            })

        # Positions: map to frontend field names
        positions_out = []
        for p in positions[:20]:
            positions_out.append({
                "market_title": p.get("market_title", ""),
                "entry_price": p.get("entry_price", 0),
                "size": p.get("size", 0),
                "side": p.get("side", ""),
                "outcome": p.get("outcome", ""),
                "trader_label": p.get("trader_label", ""),
                "opened_at": p.get("opened_at", ""),
            })

        # Recent decisions: map to frontend field names
        recent_out = []
        for d in recent_decisions[:20]:
            recent_out.append({
                "timestamp": d.get("timestamp", ""),
                "action": d.get("action", ""),
                "trader_label": d.get("trader_label", ""),
                "why": d.get("why", ""),
                "market_title": d.get("market_title", ""),
                "side": d.get("side", ""),
                "price": d.get("price", ""),
                "size": d.get("size", ""),
            })

        # Determine source URL
        host = self.headers.get("Host", "localhost:8001")
        source = f"http://{host}"

        self._json({
            "data": {
                "portfolio": {
                    "initial_balance": pf["initial_balance"],
                    "cash": pf["cash"],
                    "open_value": pf["open_value"],
                    "equity": pf["equity"],
                    "realized_pnl": pf["realized_pnl"],
                    "unrealized_pnl": pf.get("unrealized_pnl", 0),
                    "pnl": pf["pnl"],
                    "roi": pf["roi"] / 100.0 if pf["roi"] is not None else 0,  # raw decimal
                    "open_positions_count": pf["open_positions_count"],
                    "total_trades": pf["total_trades"],
                    "mode": pf.get("mode", "PAPER"),
                },
                "status": {
                    "cycle": st.get("cycle_count", 0),
                    "kill_switch": bool(st.get("kill_switch", True)),
                    "running": bool(st.get("running", False)),
                    "runtime": st.get("runtime", "0s"),
                    "runtime_s": self._parse_runtime_s(st.get("runtime", "0s")),
                    "active_traders": st.get("active_traders", 0),
                    "last_check": st.get("last_check", "never"),
                    "phase": st.get("phase", "IDLE"),
                },
                "traders": traders_out,
                "positions": positions_out,
                "recent": recent_out,
                "strategy": _config.get("strategy", {}),
            },
            "source": source,
        })

    def _parse_runtime_s(self, runtime_str):
        """Parse runtime string like '28h 18m 25s' to total seconds."""
        import re
        total = 0
        for m in re.finditer(r'(\d+)([hms])', runtime_str or ""):
            val = int(m.group(1))
            unit = m.group(2)
            if unit == 'h':
                total += val * 3600
            elif unit == 'm':
                total += val * 60
            elif unit == 's':
                total += val
        return total

    # ── Market Intelligence Endpoints ──

    def _get_market_intel(self):
        """Get MarketIntel instance or error dict."""
        try:
            from market_intel import MarketIntel
            return MarketIntel()
        except ImportError as e:
            return {"error": str(e)}
        except Exception as e:
            return {"error": str(e)}

    def market_snapshot(self):
        """GET /api/market/snapshot - Global market overview."""
        mi = self._get_market_intel()
        if isinstance(mi, dict) and "error" in mi:
            self._json(mi, 503)
            return
        self._json(mi.get_market_snapshot())

    def market_signal(self):
        """GET /api/market/signal?symbol=BTC - Confluence analysis for a symbol."""
        qs = parse_qs(urlparse(self.path).query)
        symbol = qs.get("symbol", ["BTC"])[0].upper()
        mi = self._get_market_intel()
        if isinstance(mi, dict) and "error" in mi:
            self._json(mi, 503)
            return
        self._json(mi.analyze_polymarket_signal(symbol))

    def market_indicators(self):
        """GET /api/market/indicators?symbol=BTC-USD - All technical indicators."""
        qs = parse_qs(urlparse(self.path).query)
        symbol = qs.get("symbol", ["BTC-USD"])[0].upper()
        mi = self._get_market_intel()
        if isinstance(mi, dict) and "error" in mi:
            self._json(mi, 503)
            return
        self._json(mi.get_all_indicators(symbol))

    def market_backtest(self):
        """GET /api/market/backtest?symbol=BTC-USD&strategy=rsi&period=1y"""
        qs = parse_qs(urlparse(self.path).query)
        symbol = qs.get("symbol", ["BTC-USD"])[0].upper()
        strategy = qs.get("strategy", ["rsi"])[0]
        period = qs.get("period", ["1y"])[0]
        mi = self._get_market_intel()
        if isinstance(mi, dict) and "error" in mi:
            self._json(mi, 503)
            return
        result = mi.compare_strategies(symbol, period)
        # Filter to requested strategy if specified
        if strategy != "all":
            result = mi.backtest(symbol, strategy, period)
        self._json(result)

    def market_context(self):
        """GET /api/market/context - Full market context for Polymarket."""
        mi = self._get_market_intel()
        if isinstance(mi, dict) and "error" in mi:
            self._json(mi, 503)
            return
        self._json(mi.get_polymarket_context())

    def log_message(self, fmt, *args):
        if "OPTIONS" not in str(args):
            print(f"[API] {args[0]}")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
    srv = HTTPServer(("0.0.0.0", port), Handler)
    print(f"OUTCOMEIQ SHADOW API v{VERSION} on :{port}")
    print(f"  http://localhost:{port}/api/summary")
    print(f"  CORS enabled")
    print(f"  Uses same ShadowEngine & PaperWallet as dashboard")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()
