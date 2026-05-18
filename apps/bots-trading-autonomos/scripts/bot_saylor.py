#!/usr/bin/env python3
"""
Bot Saylor — Acumulación BTC/ETH tipo treasury (DCA).

Estrategia de acumulación disciplinada inspirada en el enfoque de Michael Saylor:
- DCA base semanal/diario pequeño
- DCA extra en caídas controladas (10-20% desde máximo local)
- Pausa si BTC bajo SMA200 con pendiente negativa
- Sin leverage, solo spot/paper
- Salida parcial solo si tesis se invalida

Reglas:
1. Si BTC > SMA200 y volatilidad_30d < umbral: DCA normal
2. Si BTC cae 10-20% desde máximo local y funding no está eufórico: DCA extra pequeño
3. Si drawdown cartera > límite o vol > umbral: pausar compras, no vender en pánico
"""

import json
import os
import sys
from pathlib import Path
from datetime import datetime, timezone

PROJECT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_DIR))

import psycopg

DB_URL = os.getenv('DATABASE_URL', 'postgresql:///bots_dashboard')
ROOT = PROJECT_DIR

# Configuración por defecto
DEFAULT_CONFIG = {
    'name': 'bot_saylor',
    'label': 'Bot Saylor (DCA Treasury)',
    'symbols': ['BTCUSDT', 'ETHUSDT'],
    'base_daily_pct': 0.005,      # 0.5% del capital por día (DCA base)
    'extra_daily_pct': 0.01,      # 1% del capital por día (DCA extra en caídas)
    'drop_threshold_low': 0.10,    # 10% caída desde máximo local
    'drop_threshold_high': 0.20,   # 20% caída desde máximo local
    'max_drawdown_pct': 15.0,      # Pausar si drawdown cartera > 15%
    'volatility_percentile_max': 80,  # Pausar si volatilidad > percentil 80
    'max_position_pct': 0.35,      # Máximo 35% del capital en un solo activo
    'cooldown_hours': 24,          # Horas entre compras
    'sma_period': 200,             # Período SMA para filtro de tendencia
}


def get_db():
    return psycopg.connect(DB_URL)


def _parse_feed_file(feed_file):
    """Parse a feed file and return list of OHLCV dicts."""
    try:
        with open(feed_file) as f:
            lines = f.readlines()
        if len(lines) < 2:
            return []
        header = lines[0].strip().split(',')
        col_map = {name.strip().lower(): i for i, name in enumerate(header)}
        
        def get_col(row, names):
            for name in names:
                if name in col_map:
                    try:
                        return float(row[col_map[name]])
                    except (ValueError, IndexError):
                        return None
            return None
        
        ohlcv = []
        for line in lines[1:]:
            parts = line.strip().split(',')
            if len(parts) < len(header):
                continue
            c = get_col(parts, ['close', 'c'])
            if c is not None:
                ohlcv.append({'close': c})
        return ohlcv
    except Exception:
        return []


def fetch_latest_price(symbol: str) -> float | None:
    """Obtener último precio de un símbolo desde feeds locales."""
    feeds_dir = ROOT / 'runtime' / 'live'
    if not feeds_dir.exists():
        return None
    
    for feed_file in feeds_dir.glob(f'{symbol}*.csv'):
        data = _parse_feed_file(feed_file)
        if data:
            return data[-1]['close']
    return None


def fetch_sma(symbol: str, period: int = 200) -> float | None:
    """Calcular SMA de un símbolo desde feeds locales."""
    feeds_dir = ROOT / 'runtime' / 'live'
    if not feeds_dir.exists():
        return None
    
    for feed_file in feeds_dir.glob(f'{symbol}*.csv'):
        try:
            with open(feed_file) as f:
                lines = f.readlines()
            if len(lines) < period + 1:
                continue
            closes = []
            for line in lines[-(period + 1):]:
                parts = line.strip().split(',')
                if len(parts) >= 5:
                    closes.append(float(parts[4]))
            if len(closes) >= period:
                return sum(closes[-period:]) / period
        except Exception:
            continue
    return None


def fetch_recent_high(symbol: str, days: int = 30) -> float | None:
    """Obtener máximo reciente de un símbolo."""
    feeds_dir = ROOT / 'runtime' / 'live'
    if not feeds_dir.exists():
        return None
    
    for feed_file in feeds_dir.glob(f'{symbol}*.csv'):
        try:
            with open(feed_file) as f:
                lines = f.readlines()
            if len(lines) < 2:
                continue
            highs = []
            for line in lines[-(days * 24 + 1):]:  # Asumiendo datos horarios
                parts = line.strip().split(',')
                if len(parts) >= 3:
                    highs.append(float(parts[2]))  # high
            if highs:
                return max(highs)
        except Exception:
            continue
    return None


def check_bot_saylor(config: dict) -> dict:
    """
    Ejecutar lógica del Bot Saylor.
    
    Retorna:
    - action: BUY / HOLD / PAUSE
    - reason: explicación de la decisión
    - details: métricas detalladas
    """
    results = []
    
    for symbol in config.get('symbols', ['BTCUSDT']):
        price = fetch_latest_price(symbol)
        sma200 = fetch_sma(symbol, config.get('sma_period', 200))
        recent_high = fetch_recent_high(symbol, 30)
        
        if not price:
            results.append({
                'symbol': symbol,
                'action': 'SKIP',
                'reason': 'No price data available',
            })
            continue
        
        # Calcular caída desde máximo local
        drop_from_high = None
        if recent_high and recent_high > 0:
            drop_from_high = (recent_high - price) / recent_high
        
        # Determinar acción
        action = 'HOLD'
        reason = 'No trigger conditions met'
        
        # Regla 1: Pausa si BTC bajo SMA200
        if sma200 and price < sma200:
            action = 'PAUSE'
            reason = f'Price {price:.2f} < SMA200 {sma200:.2f} (bearish trend)'
        
        # Regla 2: DCA extra si caída controlada
        elif drop_from_high and config['drop_threshold_low'] <= drop_from_high <= config['drop_threshold_high']:
            action = 'BUY_EXTRA'
            reason = f'Drop from high: {drop_from_high:.1%} (threshold: {config["drop_threshold_low"]:.0%}-{config["drop_threshold_high"]:.0%})'
        
        # Regla 3: DCA normal si precio sobre SMA200
        elif sma200 and price >= sma200:
            action = 'BUY_BASE'
            reason = f'Price {price:.2f} >= SMA200 {sma200:.2f} (bullish trend)'
        
        # Regla 4: Pausa si caída extrema (>20%)
        elif drop_from_high and drop_from_high > config['drop_threshold_high']:
            action = 'PAUSE'
            reason = f'Extreme drop: {drop_from_high:.1%} > {config["drop_threshold_high"]:.0%} (possible structural break)'
        
        results.append({
            'symbol': symbol,
            'action': action,
            'reason': reason,
            'price': price,
            'sma200': sma200,
            'drop_from_high': round(drop_from_high, 4) if drop_from_high else None,
        })
    
    return {
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'config': {
            'base_daily_pct': config['base_daily_pct'],
            'extra_daily_pct': config['extra_daily_pct'],
            'drop_threshold_low': config['drop_threshold_low'],
            'drop_threshold_high': config['drop_threshold_high'],
        },
        'results': results,
    }


def main():
    config_path = ROOT / 'bot_saylor_config.json'
    config = DEFAULT_CONFIG.copy()
    
    if config_path.exists():
        try:
            with open(config_path) as f:
                config.update(json.load(f))
        except Exception:
            pass
    
    print(f"[SAYLOR] Ejecutando Bot Saylor...")
    result = check_bot_saylor(config)
    
    for r in result['results']:
        print(f"  {r['symbol']}: {r['action']} — {r['reason']}")
    
    # Guardar resultado
    output_path = ROOT / 'runtime' / 'bots' / 'bot_saylor_status.json'
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w') as f:
        json.dump(result, f, indent=2, default=str)
    
    print(f"[SAYLOR] Status guardado en {output_path}")
    return result


if __name__ == '__main__':
    main()
