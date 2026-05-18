#!/usr/bin/env python3
"""
Bot Correlation Analyzer — Calcula correlación de PnL entre bots.

Mide cuánto se mueven juntos los bots para evitar concentración de riesgo.
Si dos bots tienen correlación > 0.70, el orquestador debe penalizarlos.

Uso:
  python scripts/bot_correlation.py [--days 7] [--min-trades 5]

Salida:
  - runtime/validation/bot_correlation_matrix.json
  - Métrica de correlación en el orquestador
"""

import json
import sys
import os
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import defaultdict

PROJECT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_DIR))

import psycopg
import math

DB_URL = os.getenv('DATABASE_URL', 'postgresql:///bots_dashboard')


def get_db():
    return psycopg.connect(DB_URL)


def fetch_daily_pnl(bot_name, days=30):
    """Obtener PnL diario de un bot."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT date(ts) as day,
                       sum(pnl_usd) as daily_pnl,
                       count(*) as trades
                FROM trades
                WHERE bot_name = %s
                  AND ts >= now() - interval '%s days'
                  AND pnl_usd IS NOT NULL
                GROUP BY date(ts)
                ORDER BY day
            """, [bot_name, days])
            return {str(row[0]): float(row[1]) for row in cur.fetchall()}


def fetch_active_bots(days=30):
    """Obtener bots con actividad reciente."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT DISTINCT bot_name
                FROM trades
                WHERE ts >= now() - interval '%s days'
                  AND pnl_usd IS NOT NULL
                ORDER BY bot_name
            """, [days])
            return [row[0] for row in cur.fetchall()]


def pearson_correlation(x, y):
    """Calcular correlación de Pearson entre dos series."""
    if len(x) < 3 or len(y) < 3:
        return None
    
    n = len(x)
    sum_x = sum(x)
    sum_y = sum(y)
    sum_xy = sum(a * b for a, b in zip(x, y))
    sum_x2 = sum(a * a for a in x)
    sum_y2 = sum(b * b for b in y)
    
    denom = math.sqrt((n * sum_x2 - sum_x ** 2) * (n * sum_y2 - sum_y ** 2))
    if denom == 0:
        return 0
    
    return (n * sum_xy - sum_x * sum_y) / denom


def calculate_correlation_matrix(bots_data):
    """Calcular matriz de correlación entre todos los bots."""
    matrix = {}
    high_corr_pairs = []
    
    bot_names = list(bots_data.keys())
    
    for i, bot_a in enumerate(bot_names):
        matrix[bot_a] = {}
        for j, bot_b in enumerate(bot_names):
            if i == j:
                matrix[bot_a][bot_b] = 1.0
                continue
            
            if bot_b in matrix and bot_a in matrix[bot_b]:
                matrix[bot_a][bot_b] = matrix[bot_b][bot_a]
                continue
            
            # Alinear días
            days_a = set(bots_data[bot_a].keys())
            days_b = set(bots_data[bot_b].keys())
            common_days = sorted(days_a & days_b)
            
            if len(common_days) < 3:
                matrix[bot_a][bot_b] = None
                continue
            
            pnl_a = [bots_data[bot_a].get(d, 0) for d in common_days]
            pnl_b = [bots_data[bot_b].get(d, 0) for d in common_days]
            
            corr = pearson_correlation(pnl_a, pnl_b)
            matrix[bot_a][bot_b] = round(corr, 4) if corr is not None else None
            
            if corr is not None and corr > 0.70 and i < j:
                high_corr_pairs.append({
                    'bot_a': bot_a,
                    'bot_b': bot_b,
                    'correlation': round(corr, 4),
                    'common_days': len(common_days),
                    'recommendation': 'REDUCE_EXPOSURE' if corr > 0.85 else 'MONITOR'
                })
    
    return matrix, high_corr_pairs


def main():
    days = 30
    if '--days' in sys.argv:
        idx = sys.argv.index('--days')
        days = int(sys.argv[idx + 1]) if idx + 1 < len(sys.argv) else 30
    
    print(f"[CORR] Analizando correlación de bots (últimos {days} días)...")
    
    bots = fetch_active_bots(days=days)
    print(f"[CORR] Bots activos: {len(bots)}")
    
    bots_data = {}
    for bot in bots:
        daily = fetch_daily_pnl(bot, days=days)
        if len(daily) >= 3:
            bots_data[bot] = daily
            print(f"  {bot}: {len(daily)} días con actividad")
    
    if len(bots_data) < 2:
        print("[CORR] Necesita al menos 2 bots con datos para correlación")
        return
    
    matrix, high_corr = calculate_correlation_matrix(bots_data)
    
    # Guardar resultado
    output_path = PROJECT_DIR / 'runtime' / 'validation' / 'bot_correlation_matrix.json'
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    report = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'days_analyzed': days,
        'bots_analyzed': list(bots_data.keys()),
        'matrix': matrix,
        'high_correlation_pairs': high_corr,
        'threshold': 0.70,
        'recommendation': 'Reduce exposure for pairs with correlation > 0.70'
    }
    
    with open(output_path, 'w') as f:
        json.dump(report, f, indent=2, default=str)
    
    print(f"\n[CORR] Matriz guardada en {output_path}")
    
    if high_corr:
        print(f"\n[CORR] ⚠️  Pares con alta correlación (>{report['threshold']}):")
        for pair in high_corr:
            print(f"  {pair['bot_a']} ↔ {pair['bot_b']}: {pair['correlation']:.2%} → {pair['recommendation']}")
    else:
        print(f"\n[CORR] ✅ No hay pares con correlación > {report['threshold']}")


if __name__ == '__main__':
    main()
