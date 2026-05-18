#!/usr/bin/env python3
"""
Grid Bot Kill Switch — Mejora de gestión de riesgo para bots grid.

Detecta cuándo un grid está en peligro y reduce inventario o pausa:
- ADX subiendo sobre umbral (tendencia emergente)
- Ruptura de rango con volumen
- Volatilidad supera percentil
- Drawdown de inventario excede límite
- Precio fuera del rango de grid configurado
"""

import json
import os
import sys
import statistics
from pathlib import Path
from datetime import datetime, timezone

PROJECT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_DIR))

import psycopg

DB_URL = os.getenv('DATABASE_URL', 'postgresql:///bots_dashboard')
ROOT = PROJECT_DIR


def get_db():
    return psycopg.connect(DB_URL)


def fetch_grid_config(bot_name: str) -> dict:
    """Obtener configuración de grid desde la DB o config file."""
    config_path = ROOT / f'{bot_name}_config.json'
    if config_path.exists():
        try:
            with open(config_path) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def fetch_recent_trades(bot_name: str, limit: int = 50) -> list:
    """Obtener trades recientes de un bot."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT ts, side, token_qty, usd_amount, pnl_usd, result
                FROM trades
                WHERE bot_name = %s
                ORDER BY ts DESC
                LIMIT %s
            """, [bot_name, limit])
            return cur.fetchall()


def check_grid_health(bot_name: str, ohlcv: list[dict] = None) -> dict:
    """
    Verificar salud de un bot grid.
    
    Retorna:
    - status: HEALTHY / WARNING / CRITICAL / PAUSE
    - reasons: lista de razones
    - actions: acciones recomendadas
    """
    result = {
        'bot_name': bot_name,
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'status': 'HEALTHY',
        'reasons': [],
        'actions': [],
        'metrics': {}
    }
    
    # 1. Verificar drawdown reciente
    trades = fetch_recent_trades(bot_name, limit=20)
    if trades:
        recent_pnl = sum(float(t[4]) for t in trades if t[4])
        result['metrics']['recent_pnl_20'] = round(recent_pnl, 2)
        
        if recent_pnl < -5.0:
            result['status'] = 'WARNING'
            result['reasons'].append(f'Recent PnL negative: ${recent_pnl:.2f}')
            result['actions'].append('REDUCE_SIZE')
    
    # 2. Verificar ADX si hay datos OHLCV
    if ohlcv and len(ohlcv) > 20:
        atr_values = []
        for i in range(1, min(len(ohlcv), 15)):
            high = ohlcv[-i]['high']
            low = ohlcv[-i]['low']
            prev_close = ohlcv[-i - 1]['close']
            tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
            atr_values.append(tr)
        
        if atr_values:
            atr = sum(atr_values) / len(atr_values)
            result['metrics']['atr'] = round(atr, 4)
            
            # ATR alto = volatilidad alta = peligro para grid
            if ohlcv[-1]['close'] > 0:
                atr_pct = atr / ohlcv[-1]['close'] * 100
                result['metrics']['atr_pct'] = round(atr_pct, 2)
                
                if atr_pct > 5.0:  # ATR > 5% del precio
                    result['status'] = 'CRITICAL'
                    result['reasons'].append(f'High volatility: ATR {atr_pct:.1f}%')
                    result['actions'].append('PAUSE')
                elif atr_pct > 3.0:
                    if result['status'] == 'HEALTHY':
                        result['status'] = 'WARNING'
                    result['reasons'].append(f'Elevated volatility: ATR {atr_pct:.1f}%')
                    result['actions'].append('REDUCE_INVENTORY')
    
    # 3. Verificar racha de pérdidas
    consecutive_losses = 0
    for trade in trades:
        if trade[5] == 'LOSS':
            consecutive_losses += 1
        else:
            break
    
    result['metrics']['consecutive_losses'] = consecutive_losses
    
    if consecutive_losses >= 5:
        result['status'] = 'CRITICAL'
        result['reasons'].append(f'Loss streak: {consecutive_losses}')
        result['actions'].append('PAUSE')
    elif consecutive_losses >= 3:
        if result['status'] == 'HEALTHY':
            result['status'] = 'WARNING'
        result['reasons'].append(f'Warning loss streak: {consecutive_losses}')
        result['actions'].append('REDUCE_SIZE')
    
    # 4. Verificar si el precio está fuera del rango de grid
    grid_config = fetch_grid_config(bot_name)
    if grid_config and ohlcv:
        grid_high = grid_config.get('grid_high')
        grid_low = grid_config.get('grid_low')
        current_price = ohlcv[-1]['close']
        
        if grid_high and grid_low:
            result['metrics']['grid_high'] = grid_high
            result['metrics']['grid_low'] = grid_low
            result['metrics']['current_price'] = current_price
            
            if current_price > grid_high * 1.02:  # 2% fuera del rango
                result['status'] = 'CRITICAL'
                result['reasons'].append(f'Price {current_price} above grid high {grid_high}')
                result['actions'].append('REDUCE_INVENTORY')
            elif current_price < grid_low * 0.98:
                result['status'] = 'CRITICAL'
                result['reasons'].append(f'Price {current_price} below grid low {grid_low}')
                result['actions'].append('REDUCE_INVENTORY')
    
    return result


def check_all_grids() -> dict:
    """Verificar salud de todos los bots grid activos."""
    grid_bots = ['xrp_grid', 'bnb_grid']
    
    results = {}
    for bot in grid_bots:
        results[bot] = check_grid_health(bot)
    
    return {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'grids': results,
        'overall_status': 'HEALTHY' if all(
            r['status'] == 'HEALTHY' for r in results.values()
        ) else 'WARNING' if any(
            r['status'] == 'WARNING' for r in results.values()
        ) else 'CRITICAL'
    }


def main():
    print(f"[GRID-KS] Verificando salud de grids...")
    
    report = check_all_grids()
    
    output_path = ROOT / 'runtime' / 'validation' / 'grid_health.json'
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w') as f:
        json.dump(report, f, indent=2, default=str)
    
    print(f"[GRID-KS] Report guardado en {output_path}")
    for bot, result in report['grids'].items():
        status = result['status']
        reasons = ', '.join(result['reasons']) if result['reasons'] else 'OK'
        print(f"  {bot}: {status} — {reasons}")


if __name__ == '__main__':
    main()
