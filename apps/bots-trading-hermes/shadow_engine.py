"""
Shadow Engine v2 — Multi-trader copy engine with market resolution.

Supports:
- Multiple simultaneous trader sources
- Market resolution detection (checks if 15-min markets closed)
- P&L calculation on resolved positions
- WATCH → CHECK → SIMULATE → LOG cycle per trader
"""

import csv, json, os, time, urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import polymarket_api as api
from paper_wallet import PaperWallet


class DecisionLogger:
    def __init__(self, data_dir: str = "data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.log_file = self.data_dir / "decision_log.csv"
        self._init_csv()

    def _init_csv(self):
        if not self.log_file.exists():
            with open(self.log_file, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["timestamp","market_id","market_title","side","price","size",
                           "action","why","trader_outcome","trader_label"])

    def log_decision(self, market_id, market_title, side, price, size,
                     action, why, trader_outcome="", trader_label=""):
        with open(self.log_file, "a", newline="") as f:
            w = csv.writer(f)
            w.writerow([
                datetime.now(timezone.utc).strftime("%H:%M:%S"),
                (market_id or "")[:20], (market_title or "")[:50],
                side or "", f"{float(price or 0):.3f}", f"{float(size or 0):.2f}",
                action, why[:120], trader_outcome or "", trader_label or "",
            ])

    def get_recent(self, limit=50):
        if not self.log_file.exists():
            return []
        with open(self.log_file) as f:
            return list(csv.DictReader(f))[-limit:][::-1]

    def get_all(self):
        if not self.log_file.exists():
            return []
        with open(self.log_file) as f:
            return list(csv.DictReader(f))


class ShadowEngine:
    """Multi-trader copy engine with market resolution."""

    def __init__(self, config: dict):
        self.config = config
        self.traders = [t for t in config.get("traders", []) if t.get("enabled", True)]
        self.data_dir = Path(config.get("data_dir", "data"))
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.wallet = PaperWallet(
            initial_balance=float(config.get("initial_balance", 200)),
            data_dir=str(self.data_dir),
        )
        self.logger = DecisionLogger(data_dir=str(self.data_dir))
        self.state_file = self.data_dir / "engine_state.json"
        self.last_check_file = self.data_dir / "last_check.json"
        self.last_seen: dict[str, set] = {}
        self.cycle_count = 0
        self.running = False
        self.started_at = time.time()
        self.kill_switch = config.get("strategy", {}).get("kill_switch", True)
        self._load_state()

    def _save_state(self):
        with open(self.state_file, "w") as f:
            json.dump({
                "started_at": self.started_at,
                "last_seen": {k: list(v) for k, v in self.last_seen.items()},
                "cycle_count": self.cycle_count,
            }, f, indent=2)

    def _load_state(self):
        if self.state_file.exists():
            try:
                with open(self.state_file) as f:
                    s = json.load(f)
                self.last_seen = {k: set(v) for k, v in s.get("last_seen", {}).items()}
                self.cycle_count = s.get("cycle_count", 0)
                self.started_at = s.get("started_at", time.time())
            except:
                self.started_at = time.time()
        else:
            self.started_at = time.time()

    def get_runtime(self) -> str:
        """Get human-readable runtime string."""
        elapsed = time.time() - self.started_at
        h, r = divmod(int(elapsed), 3600)
        m, s = divmod(r, 60)
        if h > 0:
            return f"{h}h {m}m {s}s"
        elif m > 0:
            return f"{m}m {s}s"
        else:
            return f"{s}s"

    def _trade_key(self, trade: dict) -> str:
        return f"{trade.get('conditionId','')}_{trade.get('timestamp','')}_{trade.get('side','')}_{trade.get('price','')}"

    def _update_last_check(self):
        with open(self.last_check_file, "w") as f:
            f.write(datetime.now(timezone.utc).strftime("%H:%M:%S"))

    def get_agent_status(self) -> dict:
        return {
            "running": self.running,
            "cycle": self.cycle_count,
            "phase": "RUNNING" if self.running else "IDLE",
            "last_check": self._get_last_check(),
            "kill_switch": self.kill_switch,
            "active_traders": len(self.traders),
            "runtime": self.get_runtime(),
        }

    def _get_last_check(self) -> str:
        if self.last_check_file.exists():
            try: return self.last_check_file.read_text().strip()
            except: pass
        return "never"

    def _get_market_closed_state(self, pos: dict) -> tuple[bool, float | None]:
        """
        Check if a market is closed and return its final outcome price.
        Tries multiple API endpoints since resolved markets disappear from some endpoints.
        Returns (is_closed, final_price).
        """
        slug = pos.get("market_slug", "")
        market_id = pos.get("market_id", "")
        pos_outcome = pos.get("outcome", "Up")

        # Strategy 1: Try Gamma /markets?slug (works for active markets)
        if slug:
            try:
                market = api.get_market_by_slug(slug)
                if market:
                    closed = market.get("closed", False)
                    end_date_str = market.get("endDate")
                    end_date_passed = False
                    if end_date_str:
                        try:
                            end_date = datetime.fromisoformat(end_date_str.replace("Z", "+00:00"))
                            if end_date < datetime.now(timezone.utc):
                                end_date_passed = True
                        except Exception:
                            pass

                    if not closed and not end_date_passed:
                        return False, None

                    # Market is closed — extract outcome price
                    price = self._extract_outcome_price(market, pos_outcome)
                    if price is not None:
                        return True, price
            except Exception:
                pass

        # Strategy 2: Try Gamma /events?condition_id (works for resolved markets)
        if market_id:
            try:
                price = self._resolve_via_events_api(pos)
                if price is not None:
                    return True, price
            except Exception:
                pass

        # Strategy 3: Time-based fallback — if position is old enough,
        # the 15-min market has certainly resolved
        opened_str = pos.get("opened_at", "")
        if opened_str:
            try:
                opened_dt = datetime.fromisoformat(opened_str.replace("Z", "+00:00"))
                age_hours = (datetime.now(timezone.utc) - opened_dt).total_seconds() / 3600
                if age_hours > 1.0:
                    # Last resort: scratch at 0.5
                    return True, 0.5
            except Exception:
                pass

        return False, None

    def _extract_outcome_price(self, market: dict, pos_outcome: str) -> float | None:
        """Extract the final outcome price from a market dict."""
        outcomes = api._parse_json_field(market.get("outcomes", "[]"))
        prices = api._parse_json_field(market.get("outcomePrices", "[]"))
        if not isinstance(outcomes, list) or not isinstance(prices, list):
            return None
        try:
            idx = outcomes.index(pos_outcome)
            return float(prices[idx])
        except (ValueError, IndexError):
            try:
                idx = outcomes.index("Yes") if pos_outcome in ("Up", "Yes") else outcomes.index("No")
                return float(prices[idx])
            except (ValueError, IndexError):
                return None

    def resolve_positions(self) -> list[dict]:
        """
        Check all open positions against Polymarket API.
        If a market has closed (closed=True or endDate passed), settle the position.
        Uses multiple resolution strategies since resolved markets disappear from some endpoints.
        Returns list of resolution events.
        """
        resolved = []
        positions = self.wallet.get_open_positions()

        for pos in positions:
            if pos.get("status") != "open":
                continue

            slug = pos.get("market_slug", "")
            market_id = pos.get("market_id", "")
            if not slug and not market_id:
                continue

            try:
                is_closed, final_price = self._get_market_closed_state(pos)

                if not is_closed or final_price is None:
                    continue

                closed_pos = self.wallet.close_position(pos["id"], final_price)
                if closed_pos:
                    pnl = closed_pos.get("pnl", 0)
                    result = "WON" if pnl > 0 else "LOST"
                    resolved.append({
                        "market_title": pos.get("market_title", ""),
                        "entry": pos.get("entry_price", 0),
                        "exit": final_price,
                        "pnl": pnl,
                        "result": result,
                    })
                    self.logger.log_decision(
                        pos.get("market_id", ""), pos.get("market_title", ""),
                        pos.get("side", ""), pos.get("entry_price", 0),
                        pos.get("size", 0), "RESOLVED",
                        f"Market closed. Outcome: {result}. PnL: ${pnl:.2f}",
                        result, pos.get("trader_label", ""),
                    )

            except Exception:
                continue
        return resolved

    def _resolve_via_events_api(self, pos: dict) -> float | None:
        """
        Try to resolve a position via the Gamma events API using condition_id.
        Returns the final outcome price (0.0 or 1.0 for binary markets), or None.
        """
        try:
            market_id = pos.get("market_id", "")
            if not market_id:
                return None
            # Use condition_id parameter which works for resolved markets
            events = api._get(f"{api.GAMMA}/events?condition_id={urllib.parse.quote(market_id)}")
            if not events:
                return None
            event = events[0] if isinstance(events, list) else events
            markets_data = api._parse_json_field(event.get("markets", "[]"))
            if not isinstance(markets_data, list):
                return None
            for m in markets_data:
                m_id = m.get("id", "") or m.get("conditionId", "")
                if m_id == market_id:
                    return self._extract_outcome_price(m, pos.get("outcome", "Up"))
            return None
        except Exception:
            return None

    def run_cycle(self) -> list[dict]:
        """Run one full cycle: resolve positions, then check all traders."""
        all_decisions = []

        # First: resolve any closed markets
        resolved = self.resolve_positions()
        all_decisions.extend(resolved)

        self.cycle_count += 1
        strategy = self.config.get("strategy", {})

        if self.kill_switch:
            self.running = False
            return [{"action":"KILLED","why":"Kill switch ON","time":datetime.now(timezone.utc).strftime("%H:%M:%S")}]

        self.running = True

        # Check each trader
        for trader in self.traders:
            addr = trader["wallet"]
            label = trader.get("label", addr[:10])
            expected_dir = trader.get("direction", "BUY_UP")

            if addr not in self.last_seen:
                self.last_seen[addr] = set()

            try:
                trades = api.get_trader_trades(addr, limit=20)
                if not trades:
                    continue

                new_trades = []
                for t in trades:
                    key = self._trade_key(t)
                    if key not in self.last_seen[addr]:
                        new_trades.append(t)
                        self.last_seen[addr].add(key)

                if not new_trades:
                    continue

            except Exception:
                continue

            # Process each new trade
            for trade in new_trades:
                market_title = trade.get("title", "Unknown")
                side = trade.get("side", "BUY")
                try: price = float(trade.get("price", 0.5))
                except: price = 0.5
                try: size = float(trade.get("size", 0))
                except: size = 0
                outcome = trade.get("outcome", "Up")
                condition_id = trade.get("conditionId", "")
                market_slug = trade.get("slug", "")
                market_id = condition_id or market_slug

                # ── CHECK ──
                reasons = [f"source: {label}"]
                passed = True
                reasons.append("approved trader")

                # Market type check
                if "up or down" in market_title.lower():
                    reasons.append("allowed market type")
                else:
                    reasons.append("market type not in allowed list")
                    passed = False

                # Size check
                min_size = strategy.get("min_leader_size", 5.0)
                if size >= min_size:
                    reasons.append(f"size ${size:.2f} ≥ ${min_size:.2f} threshold")
                else:
                    reasons.append(f"size ${size:.2f} < ${min_size:.2f} threshold")
                    passed = False

                # Price check
                max_entry = strategy.get("max_entry_price", 0.95)
                if price <= max_entry:
                    reasons.append(f"price ${price:.3f} ≤ ${max_entry:.3f}")
                else:
                    reasons.append(f"price ${price:.3f} > ${max_entry:.3f}")
                    passed = False

                # Direction check (optional soft filter)
                expected_side = "Up" if "UP" in expected_dir.upper() else "Down"
                if outcome.lower() != expected_side.lower():
                    reasons.append(f"direction {outcome} ≠ {expected_side} (soft)")
                    # Not a hard fail — just note it

                # ── MARKET INTELLIGENCE CHECK (optional) ──
                # If market analysis strongly contradicts the trade direction, skip
                try:
                    from market_intel import MarketIntel
                    mi = MarketIntel()
                    # Determine the base asset from the market title
                    base_asset = None
                    title_lower = market_title.lower()
                    for asset in ["BTC", "ETH", "SOL", "XRP", "BNB"]:
                        if asset.lower() in title_lower:
                            base_asset = asset
                            break
                    if base_asset:
                        signal = mi.analyze_polymarket_signal(base_asset)
                        rec = signal.get("recommendation", "NEUTRAL")
                        score = signal.get("confluence_score", 0)
                        # Only skip if STRONG contradiction
                        if "UP" in outcome.upper() and rec == "STRONG_DOWN":
                            reasons.append(f"market intel: {rec} (score={score})")
                            passed = False
                            self.logger.log_decision(market_id, market_title, side, price, size,
                                                    "SKIP", ", ".join(reasons), outcome, label)
                            all_decisions.append({
                                "market_id": market_id, "market_title": market_title,
                                "side": side, "price": price, "size": size,
                                "action": "SKIP", "why": ", ".join(reasons),
                                "trader": label,
                            })
                            continue
                        elif "DOWN" in outcome.upper() and rec == "STRONG_UP":
                            reasons.append(f"market intel: {rec} (score={score})")
                            passed = False
                            self.logger.log_decision(market_id, market_title, side, price, size,
                                                    "SKIP", ", ".join(reasons), outcome, label)
                            all_decisions.append({
                                "market_id": market_id, "market_title": market_title,
                                "side": side, "price": price, "size": size,
                                "action": "SKIP", "why": ", ".join(reasons),
                                "trader": label,
                            })
                            continue
                        else:
                            reasons.append(f"market intel: {rec} (score={score})")
                except ImportError:
                    pass  # market_intel not available, skip this check
                except Exception as e:
                    reasons.append(f"market intel error: {e}")

                if not passed:
                    self.logger.log_decision(market_id, market_title, side, price, size,
                                            "SKIP", ", ".join(reasons), outcome, label)
                    all_decisions.append({
                        "market_id": market_id, "market_title": market_title,
                        "side": side, "price": price, "size": size,
                        "action": "SKIP", "why": ", ".join(reasons),
                        "trader": label,
                    })
                    continue

                # ── SIMULATE ──
                max_exposure = strategy.get("max_exposure_total", 100.0)
                per_market = strategy.get("max_exposure_per_market", 20.0)
                bet_size = min(strategy.get("default_bet_size", 10.0), size, per_market)

                can_open, reason = self.wallet.can_open_trade(bet_size, max_exposure)
                if not can_open:
                    reasons.append(reason)
                    self.logger.log_decision(market_id, market_title, side, price, bet_size,
                                            "SKIP", ", ".join(reasons), outcome, label)
                    all_decisions.append({
                        "market_id": market_id, "market_title": market_title,
                        "side": side, "price": price, "size": bet_size,
                        "action": "SKIP", "why": ", ".join(reasons),
                        "trader": label,
                    })
                    continue

                # Execute paper trade
                position = self.wallet.open_position(
                    market_id, market_title, side, price, bet_size, outcome,
                    trader_label=label, market_slug=market_slug,
                )

                why_text = ", ".join(reasons)
                self.logger.log_decision(market_id, market_title, side, price, bet_size,
                                        "COPY", why_text, outcome, label)
                all_decisions.append({
                    "market_id": market_id, "market_title": market_title,
                    "side": side, "price": price, "size": bet_size,
                    "action": "COPY", "why": why_text,
                    "trader": label, "position_id": position.get("id"),
                })

        self._update_last_check()
        self._save_state()
        self.running = False
        return all_decisions

    def toggle_kill_switch(self):
        self.kill_switch = not self.kill_switch
        return self.kill_switch

    def get_summary(self) -> dict:
        ws = self.wallet.get_stats()
        return {
            "agent_status": self.get_agent_status(),
            "wallet": ws,
            "open_positions": self.wallet.get_open_positions(),
            "recent_trades": self.wallet.get_recent_trades(limit=10),
            "decision_log": self.logger.get_recent(limit=40),
            "strategy": self.config.get("strategy", {}),
            "traders": [{"label": t["label"], "addr": t["wallet"][:12]+"...", "dir": t.get("direction","")}
                       for t in self.traders],
        }
