"""
TradingView Market Intelligence Module v3
Integrates tradingview-mcp-server for market data, technical analysis,
backtesting, and sentiment analysis into the copy-trading system.

Uses:
- trading.py wrapper (via subprocess) for prices and sentiment
- tradingview-mcp-server library directly for indicators and backtesting

Usage:
    from market_intel import MarketIntel
    mi = MarketIntel()
    btc = mi.get_btc_price()
    signal = mi.analyze_polymarket_signal("BTC")
    backtest = mi.backtest("BTC-USD", "rsi", "1y")
"""

import json
import subprocess
import sys
import pandas as pd
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

PROJECT_DIR = Path("/Volumes/Almacen/Desarrollo/bots-trading-hermes")
TRADING_PY = Path.home() / ".openclaw" / "tools" / "trading.py"

# ── Imports from venv ──
VENV_SITE = PROJECT_DIR / ".venv" / "lib"
if VENV_SITE.exists():
    for p in VENV_SITE.iterdir():
        if p.is_dir() and p.name.startswith("python"):
            site_pkgs = p / "site-packages"
            if site_pkgs.exists() and str(site_pkgs) not in sys.path:
                sys.path.insert(0, str(site_pkgs))
            break

try:
    from tradingview_mcp.core.services.backtest_service import (
        run_backtest, compare_strategies, walk_forward_backtest,
        calc_rsi, calc_macd, calc_bollinger, calc_supertrend, calc_donchian, calc_ema,
        _fetch_ohlcv,
    )
    _TV_AVAILABLE = True
except ImportError:
    _TV_AVAILABLE = False

CACHE_DIR = PROJECT_DIR / "data"


def _run_trading_py(command: str, *args) -> dict:
    if not TRADING_PY.exists():
        return {"error": f"trading.py not found at {TRADING_PY}"}
    cmd = [sys.executable, str(TRADING_PY), command] + list(args)
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            return {"error": result.stderr.strip() or result.stdout.strip()}
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        return {"error": "Command timed out"}
    except json.JSONDecodeError as e:
        return {"error": f"JSON parse error: {e}", "raw": result.stdout[:500]}
    except Exception as e:
        return {"error": str(e)}


def _cache_path(name: str) -> Path:
    return CACHE_DIR / f"mi_{name}.json"


def _read_cache(name: str, max_age: int = 60) -> Optional[dict]:
    p = _cache_path(name)
    if not p.exists():
        return None
    age = datetime.now().timestamp() - p.stat().st_mtime
    if age > max_age:
        return None
    try:
        return json.loads(p.read_text())
    except:
        return None


def _write_cache(name: str, data: dict):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _cache_path(name).write_text(json.dumps(data, indent=2, default=str))


def _get_ohlcv(symbol: str, interval: str = "1d", period: str = "6mo") -> dict:
    """
    Fetch OHLCV data using yfinance.
    Returns dict with keys: open, high, low, close, volume (each a list).
    """
    try:
        import yfinance as yf
        data = yf.download(symbol, period=period, interval=interval, progress=False)
        if data.empty:
            return {}
        # Handle multi-level columns from yfinance
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.get_level_values(0)
        return {
            "open": data["Open"].tolist(),
            "high": data["High"].tolist(),
            "low": data["Low"].tolist(),
            "close": data["Close"].tolist(),
            "volume": data["Volume"].tolist(),
        }
    except Exception as e:
        return {}


def _safe_last(values):
    """Get last non-None value from a list."""
    if not values:
        return None
    for v in reversed(values):
        if v is not None:
            return v
    return None


class MarketIntel:
    """Market intelligence from TradingView MCP."""
    
    # ── Prices (via trading.py wrapper) ──
    
    def get_price(self, symbol: str, use_cache: bool = True) -> dict:
        cache_key = f"price_{symbol}"
        if use_cache:
            cached = _read_cache(cache_key)
            if cached:
                return cached
        data = _run_trading_py("price", symbol)
        if isinstance(data, dict) and "error" not in data:
            _write_cache(cache_key, data)
        return data
    
    def get_market_snapshot(self, use_cache: bool = True) -> dict:
        if use_cache:
            cached = _read_cache("snapshot")
            if cached:
                return cached
        data = _run_trading_py("snapshot")
        if isinstance(data, dict) and "error" not in data:
            _write_cache("snapshot", data)
        return data
    
    def get_btc_price(self) -> dict:
        return self.get_price("BTC-USD")
    
    def get_eth_price(self) -> dict:
        return self.get_price("ETH-USD")
    
    # ── Technical Indicators (via library + OHLCV) ──
    
    def get_rsi(self, symbol: str, period: int = 14, interval: str = "1d") -> dict:
        if not _TV_AVAILABLE:
            return {"value": None, "period": period, "signal": "unavailable"}
        ohlcv = _get_ohlcv(symbol, interval)
        if not ohlcv or not ohlcv.get("close"):
            return {"value": None, "period": period, "signal": "no_data"}
        values = calc_rsi(ohlcv["close"], period)
        current = _safe_last(values)
        if current is not None:
            signal = "oversold" if current < 30 else "overbought" if current > 70 else "neutral"
            return {"value": round(current, 2), "period": period, "signal": signal}
        return {"value": None, "period": period, "signal": "unknown"}
    
    def get_macd(self, symbol: str, interval: str = "1d") -> dict:
        if not _TV_AVAILABLE:
            return {"macd": None, "signal": None, "direction": "unavailable"}
        ohlcv = _get_ohlcv(symbol, interval)
        if not ohlcv or not ohlcv.get("close"):
            return {"macd": None, "signal": None, "direction": "no_data"}
        result = calc_macd(ohlcv["close"])
        if isinstance(result, dict):
            macd_val = _safe_last(result.get("macd", []))
            signal_val = _safe_last(result.get("signal", []))
            hist_val = _safe_last(result.get("histogram", []))
            direction = "bullish" if macd_val and signal_val and macd_val > signal_val else "bearish"
            return {
                "macd": round(macd_val, 4) if macd_val else None,
                "signal": round(signal_val, 4) if signal_val else None,
                "histogram": round(hist_val, 4) if hist_val else None,
                "direction": direction,
            }
        return {"macd": None, "signal": None, "direction": "unknown"}
    
    def get_bollinger(self, symbol: str, period: int = 20, interval: str = "1d") -> dict:
        if not _TV_AVAILABLE:
            return {"upper": None, "middle": None, "lower": None, "position": "unavailable"}
        ohlcv = _get_ohlcv(symbol, interval)
        if not ohlcv or not ohlcv.get("close"):
            return {"upper": None, "middle": None, "lower": None, "position": "no_data"}
        result = calc_bollinger(ohlcv["close"], period)
        if isinstance(result, dict):
            upper_list = result.get("upper", [])
            middle_list = result.get("middle", [])
            lower_list = result.get("lower", [])
            upper = _safe_last(upper_list)
            middle = _safe_last(middle_list)
            lower = _safe_last(lower_list)
            if upper and middle and lower:
                current_price = ohlcv["close"][-1]
                if current_price >= upper:
                    position = "overbought"
                elif current_price <= lower:
                    position = "oversold"
                elif current_price > middle:
                    position = "above_middle"
                else:
                    position = "below_middle"
                pct_b = (current_price - lower) / (upper - lower) if upper != lower else 0.5
                return {
                    "upper": round(upper, 2), "middle": round(middle, 2),
                    "lower": round(lower, 2), "position": position, "pct_b": round(pct_b, 3),
                }
        return {"upper": None, "middle": None, "lower": None, "position": "unknown"}
    
    def get_supertrend(self, symbol: str, period: int = 10, multiplier: float = 3.0,
                       interval: str = "1d") -> dict:
        if not _TV_AVAILABLE:
            return {"value": None, "direction": "unavailable"}
        ohlcv = _get_ohlcv(symbol, interval)
        if not ohlcv or not ohlcv.get("close"):
            return {"value": None, "direction": "no_data"}
        result = calc_supertrend(ohlcv["high"], ohlcv["low"], ohlcv["close"], period, multiplier)
        if isinstance(result, dict):
            direction = result.get("direction", "")
            upper = _safe_last(result.get("upper", []))
            lower = _safe_last(result.get("lower", []))
            # Determine direction from value if needed
            if not direction and upper and lower:
                current_price = ohlcv["close"][-1]
                direction = "up" if current_price > (upper + lower) / 2 else "down"
            return {
                "upper": round(upper, 2) if upper else None,
                "lower": round(lower, 2) if lower else None,
                "direction": str(direction) if direction else "unknown",
            }
        return {"value": None, "direction": "unknown"}
    
    def get_ema(self, symbol: str, period: int = 20, interval: str = "1d") -> dict:
        if not _TV_AVAILABLE:
            return {"value": None, "period": period}
        ohlcv = _get_ohlcv(symbol, interval)
        if not ohlcv or not ohlcv.get("close"):
            return {"value": None, "period": period}
        result = calc_ema(ohlcv["close"], period)
        current = _safe_last(result)
        return {"value": round(current, 2) if current else None, "period": period}
    
    def get_ema_cross(self, symbol: str, fast: int = 20, slow: int = 50,
                      interval: str = "1d") -> dict:
        fast_ema = self.get_ema(symbol, fast, interval)
        slow_ema = self.get_ema(symbol, slow, interval)
        fast_val = fast_ema.get("value")
        slow_val = slow_ema.get("value")
        if fast_val and slow_val:
            if fast_val > slow_val:
                signal = "golden_cross"
            elif fast_val < slow_val:
                signal = "death_cross"
            else:
                signal = "neutral"
            return {
                "fast": fast_val, "slow": slow_val,
                "fast_period": fast, "slow_period": slow,
                "signal": signal,
            }
        return {"fast": fast_val, "slow": slow_val, "signal": "unknown"}
    
    def get_donchian(self, symbol: str, period: int = 20, interval: str = "1d") -> dict:
        if not _TV_AVAILABLE:
            return {"upper": None, "middle": None, "lower": None, "signal": "unavailable"}
        ohlcv = _get_ohlcv(symbol, interval)
        if not ohlcv or not ohlcv.get("close"):
            return {"upper": None, "middle": None, "lower": None, "signal": "no_data"}
        result = calc_donchian(ohlcv["high"], ohlcv["low"], period)
        if isinstance(result, dict):
            upper_list = result.get("upper", [])
            middle_list = result.get("middle", [])
            lower_list = result.get("lower", [])
            upper = _safe_last(upper_list)
            middle = _safe_last(middle_list)
            lower = _safe_last(lower_list)
            if upper and middle and lower:
                current_price = ohlcv["close"][-1]
                if current_price >= upper:
                    signal = "breakout_up"
                elif current_price <= lower:
                    signal = "breakout_down"
                else:
                    signal = "inside"
                return {
                    "upper": round(upper, 2), "middle": round(middle, 2),
                    "lower": round(lower, 2), "signal": signal,
                }
        return {"upper": None, "middle": None, "lower": None, "signal": "unknown"}
    
    def get_all_indicators(self, symbol: str, interval: str = "1d") -> dict:
        """Get all technical indicators at once."""
        return {
            "rsi": self.get_rsi(symbol, interval=interval),
            "macd": self.get_macd(symbol, interval=interval),
            "bollinger": self.get_bollinger(symbol, interval=interval),
            "supertrend": self.get_supertrend(symbol, interval=interval),
            "ema_20": self.get_ema(symbol, 20, interval),
            "ema_50": self.get_ema(symbol, 50, interval),
            "ema_cross": self.get_ema_cross(symbol, interval=interval),
            "donchian": self.get_donchian(symbol, interval=interval),
        }
    
    # ── Sentiment (via trading.py wrapper) ──
    
    def get_sentiment(self, symbol: str) -> dict:
        cache_key = f"sentiment_{symbol}"
        cached = _read_cache(cache_key, max_age=600)
        if cached:
            return cached
        data = _run_trading_py("sentiment", symbol)
        if isinstance(data, dict) and "error" not in data:
            _write_cache(cache_key, data)
        return data
    
    # ── Backtesting (via library) ──
    
    def backtest(self, symbol: str, strategy: str = "rsi",
                 period: str = "1y", interval: str = "1d") -> dict:
        if not _TV_AVAILABLE:
            return {"error": "Backtesting not available"}
        try:
            return run_backtest(symbol, strategy, period, interval=interval)
        except Exception as e:
            return {"error": str(e)}
    
    def compare_strategies(self, symbol: str, period: str = "1y") -> dict:
        if not _TV_AVAILABLE:
            return {"error": "Backtesting not available"}
        try:
            return compare_strategies(symbol, period)
        except Exception as e:
            return {"error": str(e)}
    
    def walk_forward_test(self, symbol: str, strategy: str = "rsi",
                          period: str = "2y", n_splits: int = 3) -> dict:
        if not _TV_AVAILABLE:
            return {"error": "Backtesting not available"}
        try:
            return walk_forward_backtest(symbol, strategy, period, n_splits=n_splits)
        except Exception as e:
            return {"error": str(e)}
    
    # ── Polymarket-specific ──
    
    def get_polymarket_context(self) -> dict:
        btc = self.get_btc_price()
        eth = self.get_eth_price()
        btc_sentiment = self.get_sentiment("BTC")
        eth_sentiment = self.get_sentiment("ETH")
        snapshot = self.get_market_snapshot()
        
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "btc": {
                "price": btc.get("price") if isinstance(btc, dict) else None,
                "change_pct": btc.get("change_pct") if isinstance(btc, dict) else None,
                "sentiment": btc_sentiment.get("sentiment_label") if isinstance(btc_sentiment, dict) else None,
                "sentiment_score": btc_sentiment.get("sentiment_score") if isinstance(btc_sentiment, dict) else None,
            },
            "eth": {
                "price": eth.get("price") if isinstance(eth, dict) else None,
                "change_pct": eth.get("change_pct") if isinstance(eth, dict) else None,
                "sentiment": eth_sentiment.get("sentiment_label") if isinstance(eth_sentiment, dict) else None,
                "sentiment_score": eth_sentiment.get("sentiment_score") if isinstance(eth_sentiment, dict) else None,
            },
            "market_snapshot": snapshot if isinstance(snapshot, dict) else {},
        }
    
    def analyze_polymarket_signal(self, symbol: str = "BTC") -> dict:
        """
        Full confluence analysis for Polymarket 'Up or Down' decisions.
        Combines price momentum, RSI, MACD, Bollinger, Supertrend, EMA Cross, and sentiment.
        """
        price = self.get_price(f"{symbol}-USD")
        sentiment = self.get_sentiment(symbol)
        
        # Get all technical indicators
        indicators = self.get_all_indicators(f"{symbol}-USD") if _TV_AVAILABLE else {}
        
        score = 0
        reasons = []
        
        # ── Price momentum ──
        if isinstance(price, dict):
            change = price.get("change_pct", 0)
            if change > 2:
                score += 3; reasons.append(f"Strong upward momentum (+{change:.2f}%)")
            elif change > 1:
                score += 2; reasons.append(f"Upward momentum (+{change:.2f}%)")
            elif change > 0.5:
                score += 1; reasons.append(f"Slight upward momentum (+{change:.2f}%)")
            elif change < -2:
                score -= 3; reasons.append(f"Strong downward momentum ({change:.2f}%)")
            elif change < -1:
                score -= 2; reasons.append(f"Downward momentum ({change:.2f}%)")
            elif change < -0.5:
                score -= 1; reasons.append(f"Slight downward momentum ({change:.2f}%)")
        
        # ── RSI ──
        rsi = indicators.get("rsi", {})
        rsi_val = rsi.get("value")
        if rsi_val is not None:
            if rsi_val < 20:
                score += 3; reasons.append(f"RSI deeply oversold ({rsi_val:.1f})")
            elif rsi_val < 30:
                score += 2; reasons.append(f"RSI oversold ({rsi_val:.1f})")
            elif rsi_val < 40:
                score += 1; reasons.append(f"RSI near oversold ({rsi_val:.1f})")
            elif rsi_val > 80:
                score -= 3; reasons.append(f"RSI deeply overbought ({rsi_val:.1f})")
            elif rsi_val > 70:
                score -= 2; reasons.append(f"RSI overbought ({rsi_val:.1f})")
            elif rsi_val > 60:
                score -= 1; reasons.append(f"RSI near overbought ({rsi_val:.1f})")
        
        # ── MACD ──
        macd = indicators.get("macd", {})
        macd_direction = macd.get("direction", "")
        if macd_direction == "bullish":
            score += 2; reasons.append("MACD bullish crossover")
        elif macd_direction == "bearish":
            score -= 2; reasons.append("MACD bearish crossover")
        
        # ── Bollinger Bands ──
        bb = indicators.get("bollinger", {})
        bb_position = bb.get("position", "")
        bb_pct = bb.get("pct_b")
        if bb_position == "oversold":
            score += 2; reasons.append(f"Price at lower BB (oversold, %B={bb_pct})")
        elif bb_position == "overbought":
            score -= 2; reasons.append(f"Price at upper BB (overbought, %B={bb_pct})")
        elif bb_position == "above_middle":
            score += 1; reasons.append(f"Price above BB middle (%B={bb_pct})")
        elif bb_position == "below_middle":
            score -= 1; reasons.append(f"Price below BB middle (%B={bb_pct})")
        
        # ── Supertrend ──
        st = indicators.get("supertrend", {})
        st_dir = st.get("direction", "")
        if "up" in str(st_dir).lower():
            score += 2; reasons.append(f"Supertrend: {st_dir}")
        elif "down" in str(st_dir).lower():
            score -= 2; reasons.append(f"Supertrend: {st_dir}")
        
        # ── EMA Cross ──
        ema_cross = indicators.get("ema_cross", {})
        ema_signal = ema_cross.get("signal", "")
        if ema_signal == "golden_cross":
            score += 2; reasons.append("EMA Golden Cross (20>50)")
        elif ema_signal == "death_cross":
            score -= 2; reasons.append("EMA Death Cross (20<50)")
        
        # ── Donchian ──
        donchian = indicators.get("donchian", {})
        donchian_signal = donchian.get("signal", "")
        if donchian_signal == "breakout_up":
            score += 2; reasons.append("Donchian breakout up")
        elif donchian_signal == "breakout_down":
            score -= 2; reasons.append("Donchian breakout down")
        
        # ── Sentiment ──
        sent_score = 0
        sent_label = None
        if isinstance(sentiment, dict):
            sent_score = sentiment.get("sentiment_score", 0)
            sent_label = sentiment.get("sentiment_label")
            if sent_score > 0.6:
                score += 3; reasons.append(f"Strongly bullish Reddit ({sent_score:.2f})")
            elif sent_score > 0.3:
                score += 2; reasons.append(f"Bullish Reddit ({sent_score:.2f})")
            elif sent_score > 0.1:
                score += 1; reasons.append(f"Slightly bullish ({sent_score:.2f})")
            elif sent_score < -0.6:
                score -= 3; reasons.append(f"Strongly bearish Reddit ({sent_score:.2f})")
            elif sent_score < -0.3:
                score -= 2; reasons.append(f"Bearish Reddit ({sent_score:.2f})")
            elif sent_score < -0.1:
                score -= 1; reasons.append(f"Slightly bearish ({sent_score:.2f})")
        
        # ── Recommendation ──
        if score >= 6:
            recommendation = "STRONG_UP"
        elif score >= 3:
            recommendation = "LEAN_UP"
        elif score <= -6:
            recommendation = "STRONG_DOWN"
        elif score <= -3:
            recommendation = "LEAN_DOWN"
        else:
            recommendation = "NEUTRAL"
        
        return {
            "symbol": symbol,
            "price": price.get("price") if isinstance(price, dict) else None,
            "change_pct": price.get("change_pct") if isinstance(price, dict) else None,
            "confluence_score": score,
            "recommendation": recommendation,
            "reasons": reasons,
            "indicators": indicators,
            "sentiment_label": sent_label,
            "sentiment_score": sent_score,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
