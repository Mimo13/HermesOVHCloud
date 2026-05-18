"""
Polymarket API Wrapper — read-only access to Polymarket public APIs.

Provides methods to query:
- Gamma API: events, markets, search
- CLOB API: prices, orderbooks, history
- Data API: trades, open interest
"""

import json
import time
import urllib.request
import urllib.parse
import urllib.error
from typing import Any

GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
DATA = "https://data-api.polymarket.com"
USER_AGENT = "shadow-copy-bot/1.0"


def _get(url: str, timeout: int = 15) -> Any:
    """GET request, return parsed JSON."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.reason} for {url}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Connection error: {e.reason} for {url}") from e


def _parse_json_field(val: Any) -> Any:
    """Parse double-encoded JSON fields."""
    if isinstance(val, str):
        try:
            return json.loads(val)
        except (json.JSONDecodeError, TypeError):
            return val
    return val


# ──────────────────────────────────────────────
# Gamma API — Discovery
# ──────────────────────────────────────────────

def search_events(query: str, limit: int = 10) -> list:
    """Search events by keyword."""
    q = urllib.parse.quote(query)
    data = _get(f"{GAMMA}/public-search?q={q}&limit={limit}")
    return data.get("events", [])


def get_trending_events(limit: int = 20) -> list:
    """Get trending events by volume."""
    return _get(
        f"{GAMMA}/events"
        f"?limit={limit}&active=true&closed=false"
        f"&order=volume&ascending=false"
    )


def get_event_by_slug(slug: str) -> dict | None:
    """Get event details by slug."""
    events = _get(f"{GAMMA}/events?slug={urllib.parse.quote(slug)}")
    return events[0] if events else None


def get_market_by_slug(slug: str) -> dict | None:
    """Get market details by slug."""
    markets = _get(f"{GAMMA}/markets?slug={urllib.parse.quote(slug)}")
    return markets[0] if markets else None


# ──────────────────────────────────────────────
# CLOB API — Prices & Orderbook
# ──────────────────────────────────────────────

def get_price(token_id: str) -> dict:
    """Get current price for a token."""
    return _get(f"{CLOB}/price?token_id={token_id}&side=buy")


def get_midpoint(token_id: str) -> dict:
    """Get midpoint price."""
    return _get(f"{CLOB}/midpoint?token_id={token_id}")


def get_spread(token_id: str) -> dict:
    """Get spread."""
    return _get(f"{CLOB}/spread?token_id={token_id}")


def get_orderbook(token_id: str) -> dict:
    """Get full orderbook for a token."""
    return _get(f"{CLOB}/book?token_id={token_id}")


def get_price_history(condition_id: str, interval: str = "all", fidelity: int = 50) -> list:
    """Get price history for a market."""
    data = _get(
        f"{CLOB}/prices-history"
        f"?market={condition_id}&interval={interval}&fidelity={fidelity}"
    )
    return data.get("history", [])


# ──────────────────────────────────────────────
# Data API — Trades & Analytics
# ──────────────────────────────────────────────

def get_recent_trades(limit: int = 100, maker: str | None = None) -> list:
    """Get recent trades, optionally filtered by maker address."""
    url = f"{DATA}/trades?limit={limit}"
    if maker:
        url += f"&maker={maker}"
    trades = _get(url)
    return trades if isinstance(trades, list) else []


def get_trader_trades(maker: str, limit: int = 100) -> list:
    """Get trades by a specific trader (maker address)."""
    return get_recent_trades(limit=limit, maker=maker)


def get_open_interest(condition_id: str) -> dict:
    """Get open interest for a market."""
    return _get(f"{DATA}/oi?market={condition_id}")


# ──────────────────────────────────────────────
# Higher-Level Helpers
# ──────────────────────────────────────────────

def format_price(price_str: str) -> str:
    """Format price as percentage."""
    try:
        return f"{float(price_str) * 100:.1f}%"
    except (ValueError, TypeError):
        return str(price_str)


def format_volume(vol) -> str:
    """Format volume as human-readable."""
    try:
        v = float(vol)
        if v >= 1_000_000:
            return f"${v / 1_000_000:.1f}M"
        if v >= 1_000:
            return f"${v / 1_000:.1f}K"
        return f"${v:.0f}"
    except (ValueError, TypeError):
        return str(vol)


def parse_market_tokens(market: dict) -> tuple:
    """Parse clobTokenIds from a market dict. Returns (yes_token, no_token)."""
    tokens = _parse_json_field(market.get("clobTokenIds", "[]"))
    if isinstance(tokens, list) and len(tokens) >= 2:
        return tokens[0], tokens[1]
    return None, None


def parse_market_prices(market: dict) -> list:
    """Parse outcomePrices from a market dict."""
    prices = _parse_json_field(market.get("outcomePrices", "[]"))
    return prices if isinstance(prices, list) else []


def get_market_price_for_outcome(market_slug: str, outcome: str = "Up") -> float | None:
    """Get current price for a specific outcome in a market by slug."""
    market = get_market_by_slug(market_slug)
    if not market:
        return None
    outcomes = _parse_json_field(market.get("outcomes", "[]"))
    prices = parse_market_prices(market)
    tokens = _parse_json_field(market.get("clobTokenIds", "[]"))

    if not isinstance(outcomes, list) or not isinstance(prices, list):
        return None

    try:
        idx = outcomes.index(outcome)
        outcome_price = float(prices[idx])

        # Also get real-time price from CLOB if token ID available
        if isinstance(tokens, list) and len(tokens) > idx:
            try:
                mid = get_midpoint(tokens[idx])
                return float(mid.get("mid", outcome_price))
            except Exception:
                pass

        return outcome_price
    except (ValueError, IndexError):
        return None
