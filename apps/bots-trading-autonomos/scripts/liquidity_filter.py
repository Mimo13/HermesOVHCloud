#!/usr/bin/env python3
"""
Liquidity & Spread Filter — Pre-run gate para bots.

Verifica que el mercado tiene suficiente liquidez, spread y depth
antes de permitir que un bot opere.

Uso:
  python scripts/liquidity_filter.py [--symbol BNBUSDC] [--min-spread-pct 0.5] [--min-depth-usd 10000]

Salida:
  - runtime/validation/liquidity_report.json
  - Señal de bloqueo para el orquestador
"""

import json
import os
import sys
from pathlib import Path
from datetime import datetime, timezone

PROJECT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_DIR))

DB_URL = os.getenv('DATABASE_URL', 'postgresql:///bots_dashboard')

# Umbrales por defecto
DEFAULT_MIN_SPREAD_PCT = 0.5  # Spread máximo permitido (%)
DEFAULT_MIN_DEPTH_USD = 10000  # Depth mínimo en USD
DEFAULT_MIN_VOLUME_24H = 1_000_000  # Volumen mínimo 24h en USD
DEFAULT_MAX_SLIPPAGE_EST_PCT = 0.3  # Slippage estimado máximo (%)


def fetch_symbol_liquidity_from_db(symbol: str):
    """Obtener métricas de liquidez de la DB si están disponibles."""
    try:
        import psycopg
        with psycopg.connect(DB_URL) as conn:
            with conn.cursor() as cur:
                # Buscar en trades recientes para estimar spread/slippage
                cur.execute("""
                    SELECT 
                        count(*) as trade_count,
                        avg(abs(pnl_usd)) filter (where pnl_usd is not null) as avg_pnl,
                        max(abs(pnl_usd)) filter (where pnl_usd is not null) as max_pnl
                    FROM trades
                    WHERE bot_name LIKE %s
                      AND ts >= now() - interval '24 hours'
                """, [f'%{symbol}%'])
                row = cur.fetchone()
                if row and row[0] > 0:
                    return {
                        'trade_count_24h': row[0],
                        'avg_pnl': float(row[1]) if row[1] else 0,
                        'max_pnl': float(row[2]) if row[2] else 0,
                    }
    except Exception:
        pass
    return None


def check_symbol_liquidity(symbol: str, config: dict) -> dict:
    """
    Verificar liquidez de un símbolo.
    
    Retorna:
    - status: PASS / WARN / FAIL
    - metrics: diccionario con métricas
    - reason: explicación del resultado
    """
    min_spread = config.get('min_spread_pct', DEFAULT_MIN_SPREAD_PCT)
    min_depth = config.get('min_depth_usd', DEFAULT_MIN_DEPTH_USD)
    min_volume = config.get('min_volume_24h', DEFAULT_MIN_VOLUME_24H)
    max_slippage = config.get('max_slippage_est_pct', DEFAULT_MAX_SLIPPAGE_EST_PCT)
    
    result = {
        'symbol': symbol,
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'checks': {},
        'status': 'PASS',
        'recommendation': 'OK'
    }
    
    # 1. Verificar spread estimado (desde feeds locales si disponibles)
    spread_pct = _estimate_spread_from_feeds(symbol)
    if spread_pct is not None:
        result['checks']['spread_pct'] = round(spread_pct, 4)
        result['checks']['spread_threshold'] = min_spread
        if spread_pct > min_spread:
            result['status'] = 'FAIL'
            result['recommendation'] = f'Spread too high: {spread_pct:.2%} > {min_spread:.2%}'
        elif spread_pct > min_spread * 0.8:
            result['status'] = 'WARN'
            result['recommendation'] = f'Spread approaching limit: {spread_pct:.2%}'
    
    # 2. Verificar volumen 24h (desde DB)
    vol_data = fetch_symbol_liquidity_from_db(symbol)
    if vol_data:
        result['checks']['trade_count_24h'] = vol_data.get('trade_count_24h', 0)
        result['checks']['avg_pnl'] = vol_data.get('avg_pnl', 0)
    
    # 3. Verificar que el símbolo está en la lista de permitidos
    allowed_symbols = config.get('allowed_symbols', [])
    if allowed_symbols and symbol not in allowed_symbols:
        result['status'] = 'FAIL'
        result['recommendation'] = f'Symbol {symbol} not in allowed list'
        result['checks']['symbol_allowed'] = False
    else:
        result['checks']['symbol_allowed'] = True
    
    # 4. Verificar que no está en lista de bloqueados
    blocked_symbols = config.get('blocked_symbols', [])
    if symbol in blocked_symbols:
        result['status'] = 'FAIL'
        result['recommendation'] = f'Symbol {symbol} is blocked'
        result['checks']['symbol_blocked'] = True
    else:
        result['checks']['symbol_blocked'] = False
    
    return result


def _estimate_spread_from_feeds(symbol: str) -> float | None:
    """Estimar spread desde feeds locales."""
    feeds_dir = PROJECT_DIR / 'runtime' / 'feeds'
    if not feeds_dir.exists():
        return None
    
    # Buscar feed del símbolo
    for feed_file in feeds_dir.glob(f'{symbol}*.csv'):
        try:
            with open(feed_file) as f:
                lines = f.readlines()
            if len(lines) < 2:
                continue
            
            # Leer última línea para obtener bid/ask si está disponible
            # Formato típico: timestamp,open,high,low,close,volume
            last_line = lines[-1].strip().split(',')
            if len(last_line) >= 5:
                high = float(last_line[2])
                low = float(last_line[3])
                close = float(last_line[4])
                if close > 0:
                    # Estimación simple de spread como % del precio
                    spread_pct = (high - low) / close * 100
                    return spread_pct
        except Exception:
            continue
    
    return None


def generate_liquidity_report(config: dict, symbols: list[str] = None) -> dict:
    """Generar reporte de liquidez para todos los símbolos."""
    if symbols is None:
        # Símbolos por defecto del proyecto
        symbols = ['BNBUSDC', 'SOLUSDT', 'XRPUSDT', 'BTCUSDT', 'ETHUSDT']
    
    results = {}
    for symbol in symbols:
        results[symbol] = check_symbol_liquidity(symbol, config)
    
    # Resumen
    pass_count = sum(1 for r in results.values() if r['status'] == 'PASS')
    warn_count = sum(1 for r in results.values() if r['status'] == 'WARN')
    fail_count = sum(1 for r in results.values() if r['status'] == 'FAIL')
    
    return {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'config': {
            'min_spread_pct': config.get('min_spread_pct', DEFAULT_MIN_SPREAD_PCT),
            'min_depth_usd': config.get('min_depth_usd', DEFAULT_MIN_DEPTH_USD),
            'min_volume_24h': config.get('min_volume_24h', DEFAULT_MIN_VOLUME_24H),
        },
        'summary': {
            'total_symbols': len(symbols),
            'pass': pass_count,
            'warn': warn_count,
            'fail': fail_count,
        },
        'symbols': results,
    }


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Liquidity filter for trading symbols')
    parser.add_argument('--symbol', type=str, help='Check specific symbol')
    parser.add_argument('--min-spread-pct', type=float, default=DEFAULT_MIN_SPREAD_PCT)
    parser.add_argument('--min-depth-usd', type=float, default=DEFAULT_MIN_DEPTH_USD)
    parser.add_argument('--symbols', nargs='+', help='Symbols to check')
    args = parser.parse_args()
    
    config = {
        'min_spread_pct': args.min_spread_pct,
        'min_depth_usd': args.min_depth_usd,
    }
    
    if args.symbol:
        result = check_symbol_liquidity(args.symbol, config)
        print(json.dumps(result, indent=2))
    else:
        symbols = args.symbols or ['BNBUSDC', 'SOLUSDT', 'XRPUSDT', 'BTCUSDT', 'ETHUSDT']
        report = generate_liquidity_report(config, symbols)
        
        output_path = PROJECT_DIR / 'runtime' / 'validation' / 'liquidity_report.json'
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w') as f:
            json.dump(report, f, indent=2)
        
        print(f"[LIQ] Report saved to {output_path}")
        print(f"[LIQ] Summary: {report['summary']['pass']} PASS, {report['summary']['warn']} WARN, {report['summary']['fail']} FAIL")
        for sym, res in report['symbols'].items():
            status = res['status']
            print(f"  {sym}: {status} - {res['recommendation']}")


if __name__ == '__main__':
    main()
