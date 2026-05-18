"""
Binance Real-Time Market Data Module
Uses Binance API for live prices, klines, orderbook, and trade data.

Setup:
    from binance_data import BinanceData
    
    bd = BinanceData()  # Reads API keys from .env.local
    price = btc.get_price("BTCUSDT")
    klines = bd.get_klines("BTCUSDT", interval="5m", limit=100)
    orderbook = bd.get_orderbook("BTCUSDT", limit=10)
"""

import json
import time
import hmac
import hashlib
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path
from typing import Optional, Any
from datetime import datetime, timezone

# ── Config ──
_ENV_FILE = Path("/Users/mimo13/bots-trading-autonomos-runtime/.env.local")

def _load_env():
    keys = {}
    if _ENV_FILE.exists():
        for line in _ENV_FILE.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                keys[k.strip()] = v.strip()
    return keys

_ENV = _load_env()

BINANCE_API_KEY = _ENV.get("BINANCE_API_KEY", "")
BINANCE_API_SECRET = _ENV.get("BINANCE_API_SECRET", "")
BINANCE_BASE_URL = _ENV.get("BINANCE_BASE_URL", "https://api.binance.com")
BINANCE_TESTNET_URL = _ENV.get("BINANCE_TESTNET_BASE_URL", "https://testnet.binance.vision")
BINANCE_RECV_WINDOW = int(_ENV.get("BINANCE_RECV_WINDOW", "5000"))

# Default symbols from env
DEFAULT_SYMBOLS = _ENV.get("BINANCE_DEFAULT_SYMBOLS", "SOLUSDT,BTCUSDT,ETHUSDT").split(",")

USER_AGENT = "shadow-copy-bot/2.0"


def _request(method: str, url: str, params: dict = None, signed: bool = False,
             timeout: int = 10) -> Any:
    """Make a request to Binance API."""
    if params is None:
        params = {}
    
    if signed:
        params["timestamp"] = int(time.time() * 1000)
        params["recvWindow"] = BINANCE_RECV_WINDOW
        query = urllib.parse.urlencode(params)
        signature = hmac.new(
            BINANCE_API_SECRET.encode(), query.encode(), hashlib.sha256
        ).hexdigest()
        params["signature"] = signature
    
    if params:
        url += "?" + urllib.parse.urlencode(params)
    
    headers = {"User-Agent": USER_AGENT}
    if BINANCE_API_KEY:
        headers["X-MBX-APIKEY"] = BINANCE_API_KEY
    
    req = urllib.request.Request(url, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        error_body = e.read().decode() if e.fp else ""
        raise RuntimeError(f"HTTP {e.code}: {e.reason} - {error_body}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Connection error: {e.reason}") from e


def _get(url: str, params: dict = None, signed: bool = False) -> Any:
    return _request("GET", url, params=params, signed=signed)


class BinanceData:
    """Binance real-time market data client."""
    
    def __init__(self, api_key: str = None, api_secret: str = None,
                 base_url: str = None, testnet: bool = False):
        self.api_key = api_key or BINANCE_API_KEY
        self.api_secret = api_secret or BINANCE_API_SECRET
        self.base_url = (base_url or BINANCE_TESTNET_URL) if testnet else (base_url or BINANCE_BASE_URL)
        self._testnet = testnet
    
    # ── Prices ──
    
    def get_price(self, symbol: str) -> dict:
        """Get current price for a symbol."""
        data = _get(f"{self.base_url}/api/v3/ticker/price", {"symbol": symbol.upper()})
        return {
            "symbol": data.get("symbol", symbol),
            "price": float(data.get("price", 0)),
            "source": "binance",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    
    def get_all_prices(self) -> list:
        """Get all symbol prices."""
        return _get(f"{self.base_url}/api/v3/ticker/price")
    
    def get_24h_ticker(self, symbol: str) -> dict:
        """Get 24h ticker with full stats."""
        data = _get(f"{self.base_url}/api/v3/ticker/24hr", {"symbol": symbol.upper()})
        return {
            "symbol": data.get("symbol", symbol),
            "price": float(data.get("lastPrice", 0)),
            "open": float(data.get("openPrice", 0)),
            "high": float(data.get("highPrice", 0)),
            "low": float(data.get("lowPrice", 0)),
            "volume": float(data.get("volume", 0)),
            "quote_volume": float(data.get("quoteVolume", 0)),
            "change_pct": float(data.get("priceChangePercent", 0)),
            "trades_count": int(data.get("count", 0)),
            "source": "binance",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    
    def get_best_prices(self, symbol: str) -> dict:
        """Get best bid/ask prices."""
        data = _get(f"{self.base_url}/api/v3/ticker/bookTicker", {"symbol": symbol.upper()})
        return {
            "symbol": data.get("symbol", symbol),
            "bid": float(data.get("bidPrice", 0)),
            "bid_qty": float(data.get("bidQty", 0)),
            "ask": float(data.get("askPrice", 0)),
            "ask_qty": float(data.get("askQty", 0)),
            "spread": round(float(data.get("askPrice", 0)) - float(data.get("bidPrice", 0)), 8),
            "source": "binance",
        }
    
    # ── Klines / Candles ──
    
    def get_klines(self, symbol: str, interval: str = "5m",
                   limit: int = 100, start_time: int = None,
                   end_time: int = None) -> list:
        """
        Get kline/candlestick data.
        
        Intervals: 1m, 3m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 8h, 12h, 1d, 3d, 1w, 1M
        
        Returns list of dicts with: open, high, low, close, volume, 
        open_time, close_time, trades_count
        """
        params = {
            "symbol": symbol.upper(),
            "interval": interval,
            "limit": min(limit, 1000),
        }
        if start_time:
            params["startTime"] = start_time
        if end_time:
            params["endTime"] = end_time
        
        raw = _get(f"{self.base_url}/api/v3/klines", params)
        klines = []
        for k in raw:
            klines.append({
                "open_time": k[0],
                "close_time": k[6],
                "open": float(k[1]),
                "high": float(k[2]),
                "low": float(k[3]),
                "close": float(k[4]),
                "volume": float(k[5]),
                "quote_volume": float(k[7]),
                "trades_count": int(k[8]),
            })
        return klines
    
    def get_ohlcv(self, symbol: str, interval: str = "5m", limit: int = 100) -> dict:
        """
        Get OHLCV data as separate arrays (for technical analysis).
        Returns: {open: [], high: [], low: [], close: [], volume: [], time: []}
        """
        klines = self.get_klines(symbol, interval, limit)
        if not klines:
            return {"open": [], "high": [], "low": [], "close": [], "volume": [], "time": []}
        
        return {
            "open": [k["open"] for k in klines],
            "high": [k["high"] for k in klines],
            "low": [k["low"] for k in klines],
            "close": [k["close"] for k in klines],
            "volume": [k["volume"] for k in klines],
            "time": [k["open_time"] for k in klines],
        }
    
    # ── Orderbook ──
    
    def get_orderbook(self, symbol: str, limit: int = 20) -> dict:
        """Get orderbook depth."""
        data = _get(f"{self.base_url}/api/v3/depth", {
            "symbol": symbol.upper(),
            "limit": min(limit, 100),
        })
        return {
            "symbol": symbol.upper(),
            "bids": [[float(p), float(q)] for p, q in data.get("bids", [])],
            "asks": [[float(p), float(q)] for p, q in data.get("asks", [])],
            "last_update_id": data.get("lastUpdateId"),
            "source": "binance",
        }
    
    # ── Recent Trades ──
    
    def get_recent_trades(self, symbol: str, limit: int = 100) -> list:
        """Get recent trades."""
        data = _get(f"{self.base_url}/api/v3/trades", {
            "symbol": symbol.upper(),
            "limit": min(limit, 1000),
        })
        trades = []
        for t in data:
            trades.append({
                "id": t.get("id"),
                "price": float(t.get("price", 0)),
                "qty": float(t.get("qty", 0)),
                "quote_qty": float(t.get("quoteQty", 0)),
                "time": t.get("time"),
                "is_buyer_maker": t.get("isBuyerMaker", False),
            })
        return trades
    
    # ── Exchange Info ──
    
    def get_exchange_info(self) -> dict:
        """Get exchange trading rules and symbol information."""
        return _get(f"{self.base_url}/api/v3/exchangeInfo")
    
    def get_symbol_info(self, symbol: str) -> Optional[dict]:
        """Get info for a specific symbol."""
        info = self.get_exchange_info()
        for s in info.get("symbols", []):
            if s["symbol"] == symbol.upper():
                return s
        return None
    
    # ── Account (requires signed request) ──
    
    def get_account(self) -> dict:
        """Get account information (requires API key with read permission)."""
        return _get(f"{self.base_url}/api/v3/account", signed=True)
    
    def get_balances(self, non_zero_only: bool = True) -> list:
        """Get account balances."""
        account = self.get_account()
        balances = []
        for b in account.get("balances", []):
            free = float(b.get("free", 0))
            locked = float(b.get("locked", 0))
            total = free + locked
            if non_zero_only and total == 0:
                continue
            balances.append({
                "asset": b["asset"],
                "free": free,
                "locked": locked,
                "total": total,
            })
        return balances
    
    # ── Multi-symbol helpers ──
    
    def get_multi_prices(self, symbols: list = None) -> dict:
        """Get prices for multiple symbols."""
        if symbols is None:
            symbols = DEFAULT_SYMBOLS
        result = {}
        for sym in symbols:
            try:
                p = self.get_price(sym)
                result[sym] = p
            except Exception as e:
                result[sym] = {"error": str(e)}
        return result
    
    def get_multi_24h(self, symbols: list = None) -> dict:
        """Get 24h tickers for multiple symbols."""
        if symbols is None:
            symbols = DEFAULT_SYMBOLS
        result = {}
        for sym in symbols:
            try:
                t = self.get_24h_ticker(sym)
                result[sym] = t
            except Exception as e:
                result[sym] = {"error": str(e)}
        return result
    
    # ── Polymarket-specific helpers ──
    
    def get_polymarket_assets(self) -> dict:
        """
        Get prices for assets that Polymarket uses for 'Up or Down' markets.
        Maps Polymarket asset names to Binance symbols.
        """
        asset_map = {
            "BTC": "BTCUSDT",
            "ETH": "ETHUSDT",
            "SOL": "SOLUSDT",
            "XRP": "XRPUSDT",
            "BNB": "BNBUSDT",
            "ADA": "ADAUSDT",
            "DOGE": "DOGEUSDT",
            "LINK": "LINKUSDT",
        }
        result = {}
        for asset, symbol in asset_map.items():
            try:
                ticker = self.get_24h_ticker(symbol)
                result[asset] = {
                    "symbol": symbol,
                    "price": ticker["price"],
                    "change_pct": ticker["change_pct"],
                    "high_24h": ticker["high"],
                    "low_24h": ticker["low"],
                    "volume_24h": ticker["volume"],
                }
            except Exception as e:
                result[asset] = {"error": str(e)}
        return result
