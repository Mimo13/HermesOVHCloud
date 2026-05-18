"""
Polymarket CLOB API Client
Uses API key authentication for higher rate limits and better data.

Setup:
    from polymarket_clob import PolymarketCLOB
    
    client = PolymarketCLOB()  # Reads from env or uses defaults
    trades = client.get_trader_trades("0x...", limit=50)
    markets = client.get_markets(active=True)
"""

import json
import time
import urllib.request
import urllib.parse
import urllib.error
import os
from pathlib import Path
from typing import Any, Optional

# ── Config ──
CLOB_API_URL = "https://clob.polymarket.com"
GAMMA_API_URL = "https://gamma-api.polymarket.com"
DATA_API_URL = "https://data-api.polymarket.com"

# Load from .env.local if available
_ENV_FILE = Path("/Users/mimo13/bots-trading-autonomos-runtime/.env.local")

def _load_env():
    """Load API keys from .env.local."""
    keys = {}
    if _ENV_FILE.exists():
        for line in _ENV_FILE.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                keys[k.strip()] = v.strip()
    return keys

_ENV = _load_env()

API_KEY = _ENV.get("POLYMARKET_API_KEY", "")
API_SECRET = _ENV.get("POLYMARKET_SECRET", "")
API_PASSPHRASE = _ENV.get("POLYMARKET_PASSPHRASE", "")

USER_AGENT = "shadow-copy-bot/2.0"


def _request(method: str, url: str, data: dict = None, timeout: int = 15) -> Any:
    """Make an authenticated request to Polymarket CLOB API."""
    body = json.dumps(data).encode() if data else None
    headers = {
        "User-Agent": USER_AGENT,
        "Content-Type": "application/json",
    }
    if API_KEY:
        headers["POLY-KEY"] = API_KEY
    if API_SECRET:
        headers["POLY-SECRET"] = API_SECRET
    if API_PASSPHRASE:
        headers["POLY-PASSPHRASE"] = API_PASSPHRASE
    
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        error_body = e.read().decode() if e.fp else ""
        raise RuntimeError(f"HTTP {e.code}: {e.reason} - {error_body}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Connection error: {e.reason}") from e


def _get(url: str, timeout: int = 15) -> Any:
    return _request("GET", url, timeout=timeout)


def _post(url: str, data: dict, timeout: int = 15) -> Any:
    return _request("POST", url, data=data, timeout=timeout)


class PolymarketCLOB:
    """Authenticated Polymarket CLOB API client."""
    
    def __init__(self, api_key: str = None, api_secret: str = None, passphrase: str = None):
        self.api_key = api_key or API_KEY
        self.api_secret = api_secret or API_SECRET
        self.passphrase = passphrase or API_PASSPHRASE
        self._base = CLOB_API_URL
        self._gamma = GAMMA_API_URL
        self._data = DATA_API_URL
    
    def _headers(self):
        h = {"User-Agent": USER_AGENT, "Content-Type": "application/json"}
        if self.api_key:
            h["POLY-KEY"] = self.api_key
        if self.api_secret:
            h["POLY-SECRET"] = self.api_secret
        if self.passphrase:
            h["POLY-PASSPHRASE"] = self.passphrase
        return h
    
    def _get(self, url):
        req = urllib.request.Request(url, headers=self._headers())
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode())
    
    # ── Markets ──
    
    def get_markets(self, active: bool = True, closed: bool = False,
                    limit: int = 100, offset: int = 0) -> list:
        """Get markets with pagination."""
        params = f"?limit={limit}&offset={offset}&active={str(active).lower()}&closed={str(closed).lower()}"
        return _get(f"{self._gamma}/markets{params}")
    
    def get_market(self, condition_id: str) -> dict:
        """Get market by condition ID."""
        return _get(f"{self._gamma}/markets?condition_id={condition_id}")
    
    def get_market_by_slug(self, slug: str) -> dict:
        """Get market by slug."""
        markets = _get(f"{self._gamma}/markets?slug={urllib.parse.quote(slug)}")
        return markets[0] if markets else None
    
    # ── Prices ──
    
    def get_price(self, token_id: str, side: str = "buy") -> dict:
        """Get current price for a token."""
        return _get(f"{self._base}/price?token_id={token_id}&side={side}")
    
    def get_midpoint(self, token_id: str) -> dict:
        """Get midpoint price."""
        return _get(f"{self._base}/midpoint?token_id={token_id}")
    
    def get_spread(self, token_id: str) -> dict:
        """Get bid-ask spread."""
        return _get(f"{self._base}/spread?token_id={token_id}")
    
    def get_orderbook(self, token_id: str) -> dict:
        """Get full orderbook."""
        return _get(f"{self._base}/book?token_id={token_id}")
    
    def get_price_history(self, condition_id: str, interval: str = "all",
                          fidelity: int = 50) -> list:
        """Get price history for a market."""
        data = _get(f"{self._base}/prices-history?market={condition_id}&interval={interval}&fidelity={fidelity}")
        return data.get("history", [])
    
    # ── Trades ──
    
    def get_trades(self, limit: int = 100, maker: str = None,
                   condition_id: str = None) -> list:
        """Get recent trades with optional filters."""
        params = f"?limit={limit}"
        if maker:
            params += f"&maker={maker}"
        if condition_id:
            params += f"&condition_id={condition_id}"
        return _get(f"{self._data}/trades{params}")
    
    def get_trader_trades(self, maker: str, limit: int = 100) -> list:
        """Get trades by a specific trader."""
        return self.get_trades(limit=limit, maker=maker)
    
    # ── Open Interest ──
    
    def get_open_interest(self, condition_id: str) -> dict:
        """Get open interest for a market."""
        return _get(f"{self._data}/oi?market={condition_id}")
    
    # ── Events ──
    
    def get_events(self, active: bool = True, closed: bool = False,
                   limit: int = 50, order: str = "volume",
                   ascending: bool = False) -> list:
        """Get events."""
        params = f"?limit={limit}&active={str(active).lower()}&closed={str(closed).lower()}&order={order}&ascending={str(ascending).lower()}"
        return _get(f"{self._gamma}/events{params}")
    
    def get_trending_events(self, limit: int = 20) -> list:
        """Get trending events by volume."""
        return self.get_events(limit=limit, order="volume", ascending=False)
    
    def search_events(self, query: str, limit: int = 10) -> list:
        """Search events by keyword."""
        q = urllib.parse.quote(query)
        data = _get(f"{self._gamma}/public-search?q={q}&limit={limit}")
        return data.get("events", [])
    
    # ── Helpers ──
    
    def parse_market_tokens(self, market: dict) -> tuple:
        """Parse clobTokenIds from a market dict. Returns (yes_token, no_token)."""
        tokens = market.get("clobTokenIds", "[]")
        if isinstance(tokens, str):
            try:
                tokens = json.loads(tokens)
            except:
                return None, None
        if isinstance(tokens, list) and len(tokens) >= 2:
            return tokens[0], tokens[1]
        return None, None
    
    def parse_market_prices(self, market: dict) -> list:
        """Parse outcomePrices from a market dict."""
        prices = market.get("outcomePrices", "[]")
        if isinstance(prices, str):
            try:
                prices = json.loads(prices)
            except:
                return []
        return prices if isinstance(prices, list) else []
    
    def get_market_price_for_outcome(self, market_slug: str, outcome: str = "Up") -> Optional[float]:
        """Get current price for a specific outcome in a market."""
        market = self.get_market_by_slug(market_slug)
        if not market:
            return None
        outcomes = market.get("outcomes", "[]")
        prices = self.parse_market_prices(market)
        tokens = self.parse_market_tokens(market)
        
        if isinstance(outcomes, str):
            try:
                outcomes = json.loads(outcomes)
            except:
                return None
        
        if not isinstance(outcomes, list) or not isinstance(prices, list):
            return None
        
        try:
            idx = outcomes.index(outcome)
            outcome_price = float(prices[idx])
            
            # Get real-time price from CLOB if token available
            if tokens and len(tokens) > idx and tokens[idx]:
                try:
                    mid = self.get_midpoint(tokens[idx])
                    return float(mid.get("mid", outcome_price))
                except:
                    pass
            
            return outcome_price
        except (ValueError, IndexError):
            return None
