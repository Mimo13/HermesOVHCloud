"""
Paper Wallet — simulates a Polymarket wallet for paper trading.

Tracks:
- Cash balance
- Open positions (value, entry price)
- Total equity
- Trade history
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path


class PaperWallet:
    """Simulated paper trading wallet."""

    def __init__(self, initial_balance: float = 1000.0, data_dir: str = "data"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.wallet_file = self.data_dir / "wallet.json"
        self._load(initial_balance)

    def _load(self, initial_balance: float):
        """Load wallet state from disk or initialize."""
        if self.wallet_file.exists():
            try:
                with open(self.wallet_file) as f:
                    data = json.load(f)
                self.cash = data.get("cash", initial_balance)
                self.positions = data.get("positions", [])
                self.trade_history = data.get("trade_history", [])
                self.initial_balance = data.get("initial_balance", initial_balance)
                return
            except (json.JSONDecodeError, KeyError):
                pass

        self.cash = initial_balance
        self.positions = []
        self.trade_history = []
        self.initial_balance = initial_balance
        self._save()

    def _save(self):
        """Persist wallet state to disk."""
        with open(self.wallet_file, "w") as f:
            json.dump({
                "cash": self.cash,
                "positions": self.positions,
                "trade_history": self.trade_history,
                "initial_balance": self.initial_balance,
            }, f, indent=2)

    @property
    def open_value(self) -> float:
        """Total current value of open positions (sum of sizes)."""
        return sum(p.get("size", 0) for p in self.positions)

    @property
    def total_equity(self) -> float:
        """Cash + open positions value."""
        return self.cash + self.open_value

    @property
    def realized_pnl(self) -> float:
        """Total realized P&L from all completed trades."""
        return sum(t.get("pnl", 0) for t in self.trade_history)

    def can_open_trade(self, size: float, max_exposure: float) -> tuple[bool, str]:
        """Check if a new trade can be opened within risk limits."""
        if size > self.cash:
            return False, f"Insufficient cash: need ${size:.2f}, have ${self.cash:.2f}"
        if self.open_value + size > max_exposure:
            return False, (
                f"Would exceed max exposure: "
                f"${self.open_value:.2f} + ${size:.2f} > ${max_exposure:.2f}"
            )
        return True, "OK"

    def open_position(self, market_id: str, market_title: str, side: str,
                      price: float, size: float, outcome: str,
                      trader_label: str = "", market_slug: str = "") -> dict:
        """Record a new paper trade."""
        position = {
            "id": f"{market_id}_{datetime.now(timezone.utc).timestamp():.0f}",
            "market_id": market_id,
            "market_title": market_title,
            "market_slug": market_slug,
            "side": side,
            "entry_price": price,
            "size": size,
            "outcome": outcome,
            "trader_label": trader_label,
            "opened_at": datetime.now(timezone.utc).isoformat(),
            "status": "open",
        }
        self.cash -= size
        self.positions.append(position)
        self._save()
        return position

    def close_position(self, position_id: str, exit_price: float) -> dict | None:
        """
        Close an open position.
        For binary markets: exit_price should be 1.0 (won) or 0.0 (lost).
        For resolved markets with intermediate prices (e.g. 0.5 fallback), PnL is 0 (scratch/refund).
        """
        for i, pos in enumerate(self.positions):
            if pos.get("id") == position_id and pos.get("status") == "open":
                entry = pos["entry_price"]
                size = pos["size"]

                # Binary outcome: exit_price is 0.0 or 1.0
                if exit_price >= 0.99:
                    # Won — return full notional value
                    pnl = size * (1.0 - entry) / entry if entry > 0 else 0
                elif exit_price <= 0.01:
                    # Lost — lose the entire size
                    pnl = -size
                else:
                    # Intermediate price (e.g. 0.5 fallback / scratch / unknown)
                    # In a true binary market this shouldn't happen normally.
                    # Treat as scratch: return the size (no gain, no loss)
                    pnl = 0.0

                pnl = round(pnl, 2)
                self.cash += size + pnl
                pos["status"] = "closed"
                pos["exit_price"] = exit_price
                pos["pnl"] = pnl
                pos["closed_at"] = datetime.now(timezone.utc).isoformat()
                self.trade_history.append({
                    **pos,
                    "closed_at": pos["closed_at"],
                    "pnl": pnl,
                })
                self.positions = [p for p in self.positions if p.get("id") != position_id]
                self._save()
                return pos
        return None

    def get_open_positions(self) -> list:
        """Get all currently open positions."""
        return [p for p in self.positions if p.get("status") == "open"]

    def get_recent_trades(self, limit: int = 20) -> list:
        """Get most recent trade history."""
        return self.trade_history[-limit:][::-1]

    def get_stats(self) -> dict:
        """Get wallet stats."""
        open_pos = self.get_open_positions()
        return {
            "mode": "PAPER",
            "cash": round(self.cash, 2),
            "open_value": round(self.open_value, 2),
            "total_equity": round(self.total_equity, 2),
            "realized_pnl": round(self.realized_pnl, 2),
            "initial_balance": self.initial_balance,
            "open_positions_count": len(open_pos),
            "total_trades": len(self.trade_history),
            "overexposed": max(0, round(self.open_value - self.initial_balance * 0.8, 2)),
        }

    def reset(self, initial_balance: float | None = None):
        """Reset wallet to initial state."""
        if initial_balance:
            self.initial_balance = initial_balance
        self.cash = self.initial_balance
        self.positions = []
        self.trade_history = []
        self._save()
