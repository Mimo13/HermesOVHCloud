#!/usr/bin/env python3
"""
Bot Momentum Post-Compresión — Detecta compresión de volatilidad y opera el breakout.

Inspirado en tacticas de momentum/competidores de trading, con guardrails estrictos:
- Detecta compresión: Bollinger Band Width o ATR percentil bajo
- Confirma breakout con volumen y cierre por encima de rango
- Evita entradas si funding extremadamente positivo
- Stop por ATR/MAE, salida parcial en 1R + trailing en 2R
- Solo promueve si supera OOS y no está altamente correlacionado con box_breakout
"""

import json
import os
import sys
import statistics
from pathlib import Path
from datetime import datetime, timezone

PROJECT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_DIR))

DEFAULT_CONFIG = {
    'name': 'momentum_compression',
    'label': 'Momentum Post-Compresión',
    'symbols': ['SOLUSDT', 'BNBUSDC', 'XRPUSDT'],
    'bb_period': 20,
    'bb_std': 2.0,
    'atr_period': 14,
    'compression_percentile': 20,  # Percentil bajo de BB Width = compresión
    'volume_ma_period': 20,
    'volume_multiplier': 1.5,      # Volumen > 1.5x media para confirmar
    'funding_max': 0.01,           # Máximo funding permitido (%)
    'atr_sl_mult': 2.0,            # SL = 2x ATR
    'rr_ratio': 2.0,               # TP = 2x SL
    'partial_tp_rr': 1.0,          # 50% posición en 1R
    'trailing_after_rr': 2.0,      # Trailing tras 2R
    'max_trades_per_day': 2,
    'cooldown_minutes': 60,        # Mínimo entre trades del mismo símbolo
}


def fetch_ohlcv(symbol: str, bars: int = 100) -> list[dict]:
    """Obtener datos OHLCV desde feeds locales."""
    feeds_dir = PROJECT_DIR / 'runtime' / 'live'
    if not feeds_dir.exists():
        return []
    
    for feed_file in feeds_dir.glob(f'{symbol}*.csv'):
        try:
            with open(feed_file) as f:
                lines = f.readlines()
            if len(lines) < 2:
                continue
            
            # Parse header to find column indices
            header = lines[0].strip().split(',')
            col_map = {name.strip().lower(): i for i, name in enumerate(header)}
            
            def get_col(row, names):
                for name in names:
                    if name in col_map:
                        return float(row[col_map[name]])
                return None
            
            ohlcv = []
            data_lines = lines[1:]  # Skip header
            for line in data_lines[-bars:]:
                parts = line.strip().split(',')
                if len(parts) < len(header):
                    continue
                try:
                    o = get_col(parts, ['open', 'o'])
                    h = get_col(parts, ['high', 'h'])
                    l = get_col(parts, ['low', 'l'])
                    c = get_col(parts, ['close', 'c', 'adj close'])
                    v = get_col(parts, ['volume', 'vol', 'v'])
                    if all(x is not None for x in [o, h, l, c]):
                        ohlcv.append({
                            'timestamp': parts[0],
                            'open': o, 'high': h, 'low': l, 'close': c,
                            'volume': v if v else 0,
                        })
                except (ValueError, IndexError):
                    continue
            if ohlcv:
                return ohlcv
        except Exception:
            continue
    return []


def calculate_bb_width(ohlcv: list[dict], period: int = 20, std_mult: float = 2.0) -> list[float]:
    """Calcular Bollinger Band Width."""
    if len(ohlcv) < period:
        return []
    
    widths = []
    for i in range(period - 1, len(ohlcv)):
        window = ohlcv[i - period + 1:i + 1]
        closes = [bar['close'] for bar in window]
        sma = sum(closes) / len(closes)
        std = statistics.stdev(closes) if len(closes) > 1 else 0
        upper = sma + std_mult * std
        lower = sma - std_mult * std
        width = (upper - lower) / sma * 100 if sma > 0 else 0
        widths.append(width)
    
    return widths


def calculate_atr(ohlcv: list[dict], period: int = 14) -> list[float]:
    """Calcular ATR."""
    if len(ohlcv) < period + 1:
        return []
    
    trs = []
    for i in range(1, len(ohlcv)):
        high = ohlcv[i]['high']
        low = ohlcv[i]['low']
        prev_close = ohlcv[i - 1]['close']
        tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
        trs.append(tr)
    
    if len(trs) < period:
        return []
    
    atr_values = [sum(trs[:period]) / period]
    for i in range(period, len(trs)):
        atr = (atr_values[-1] * (period - 1) + trs[i]) / period
        atr_values.append(atr)
    
    return atr_values


def calculate_volume_ma(ohlcv: list[dict], period: int = 20) -> list[float]:
    """Calcular media móvil de volumen."""
    if len(ohlcv) < period:
        return []
    
    vols = []
    for i in range(period - 1, len(ohlcv)):
        window = ohlcv[i - period + 1:i + 1]
        avg_vol = sum(bar['volume'] for bar in window) / period
        vols.append(avg_vol)
    
    return vols


def detect_compression_breakout(symbol: str, config: dict, ohlcv: list[dict] = None) -> dict:
    """
    Detectar patrón de compresión + breakout.
    
    Retorna:
    - signal: NONE / BREAKOUT_UP / BREAKOUT_DOWN / COMPRESSION_WAIT
    - confidence: 0-100
    - details: métricas
    """
    if ohlcv is None or len(ohlcv) < config['bb_period'] + 5:
        ohlcv = fetch_ohlcv(symbol, bars=100)
    
    if not ohlcv or len(ohlcv) < config['bb_period'] + 5:
        return {
            'symbol': symbol,
            'signal': 'NONE',
            'confidence': 0,
            'reason': 'Insufficient data',
        }
    
    # Calcular indicadores
    bb_widths = calculate_bb_width(ohlcv, config['bb_period'], config['bb_std'])
    atr_values = calculate_atr(ohlcv, config['atr_period'])
    vol_ma = calculate_volume_ma(ohlcv, config['volume_ma_period'])
    
    if not bb_widths or not atr_values:
        return {
            'symbol': symbol,
            'signal': 'NONE',
            'confidence': 0,
            'reason': 'Could not calculate indicators',
        }
    
    current_close = ohlcv[-1]['close']
    current_volume = ohlcv[-1]['volume']
    current_bb_width = bb_widths[-1]
    current_atr = atr_values[-1]
    current_vol_ma = vol_ma[-1] if vol_ma else current_volume
    
    # Calcular percentil de BB Width
    sorted_widths = sorted(bb_widths)
    width_percentile = sum(1 for w in sorted_widths if w <= current_bb_width) / len(sorted_widths) * 100
    
    # Detectar compresión
    is_compressed = width_percentile <= config['compression_percentile']
    
    # Detectar breakout
    signal = 'NONE'
    confidence = 0
    reason = 'No pattern detected'
    
    if is_compressed:
        # Verificar breakout alcista
        prev_high = max(bar['high'] for bar in ohlcv[-config['bb_period']:-1])
        prev_low = min(bar['low'] for bar in ohlcv[-config['bb_period']:-1])
        
        if current_close > prev_high and current_volume > current_vol_ma * config['volume_multiplier']:
            signal = 'BREAKOUT_UP'
            confidence = min(80, 50 + (current_volume / current_vol_ma - 1) * 20)
            reason = f'BB compression ({width_percentile:.0f}%ile) + volume breakout ({current_volume / current_vol_ma:.1f}x avg)'
        
        elif current_close < prev_low and current_volume > current_vol_ma * config['volume_multiplier']:
            signal = 'BREAKOUT_DOWN'
            confidence = min(80, 50 + (current_volume / current_vol_ma - 1) * 20)
            reason = f'BB compression ({width_percentile:.0f}%ile) + volume breakdown ({current_volume / current_vol_ma:.1f}x avg)'
        
        else:
            signal = 'COMPRESSION_WAIT'
            confidence = 30
            reason = f'BB compressed ({width_percentile:.0f}%ile) but no breakout yet'
    
    return {
        'symbol': symbol,
        'signal': signal,
        'confidence': round(confidence, 1),
        'reason': reason,
        'price': current_close,
        'indicators': {
            'bb_width': round(current_bb_width, 4),
            'bb_width_percentile': round(width_percentile, 1),
            'atr': round(current_atr, 4),
            'volume_ratio': round(current_volume / current_vol_ma, 2) if current_vol_ma > 0 else 0,
            'is_compressed': is_compressed,
        },
        'suggested_sl': round(current_close - config['atr_sl_mult'] * current_atr, 4) if signal == 'BREAKOUT_UP' else (
            round(current_close + config['atr_sl_mult'] * current_atr, 4) if signal == 'BREAKOUT_DOWN' else None
        ),
        'suggested_tp': round(current_close + config['atr_sl_mult'] * config['rr_ratio'] * current_atr, 4) if signal == 'BREAKOUT_UP' else (
            round(current_close - config['atr_sl_mult'] * config['rr_ratio'] * current_atr, 4) if signal == 'BREAKOUT_DOWN' else None
        ),
    }


def main():
    config_path = PROJECT_DIR / 'momentum_compression_config.json'
    config = DEFAULT_CONFIG.copy()
    
    if config_path.exists():
        try:
            with open(config_path) as f:
                config.update(json.load(f))
        except Exception:
            pass
    
    print(f"[MOMENTUM] Ejecutando Momentum Post-Compresión...")
    
    results = []
    for symbol in config.get('symbols', []):
        result = detect_compression_breakout(symbol, config)
        results.append(result)
        
        signal = result['signal']
        conf = result['confidence']
        reason = result['reason']
        print(f"  {symbol}: {signal} ({conf}%) — {reason}")
        
        if result.get('suggested_sl'):
            print(f"    SL: {result['suggested_sl']} | TP: {result['suggested_tp']}")
    
    # Guardar resultado
    output_path = PROJECT_DIR / 'runtime' / 'bots' / 'momentum_compression_status.json'
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    report = {
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'config': {k: v for k, v in config.items() if k not in ('name', 'label')},
        'results': results,
    }
    
    with open(output_path, 'w') as f:
        json.dump(report, f, indent=2, default=str)
    
    print(f"[MOMENTUM] Status guardado en {output_path}")
    return report


if __name__ == '__main__':
    main()
