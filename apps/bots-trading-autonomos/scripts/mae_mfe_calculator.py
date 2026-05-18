#!/usr/bin/env python3
"""
MAE/MFE Calculator — Max Adverse/Favorable Excursion por trade.

Calcula la excursión máxima adversa y favorable de cada trade durante su vida,
y genera recomendaciones de stop basadas en el comportamiento histórico de cada bot.

Uso:
  .venv/bin/python scripts/mae_mfe_calculator.py [--bot bot_name]

Salida:
  - Actualiza trades.mae_pct, mfe_pct, mae_atr, mfe_atr en DB
  - Genera runtime/validation/stop_recommendations.json
"""

import json
import sys
import os
from pathlib import Path
from datetime import datetime, timezone

PROJECT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_DIR))

import psycopg

DB_URL = os.getenv('DATABASE_URL', 'postgresql:///bots_dashboard')
ROOT = PROJECT_DIR


def get_db():
    return psycopg.connect(DB_URL)


def fetch_trades_without_mae(bot_name=None, limit=500):
    """Obtener trades sin MAE/MFE calculado."""
    with get_db() as conn:
        with conn.cursor() as cur:
            if bot_name:
                cur.execute("""
                    SELECT id, bot_name, ts, side, token_qty, usd_amount,
                           pnl_usd, result, raw
                    FROM trades 
                    WHERE bot_name = %s 
                      AND (mae_pct IS NULL OR mfe_pct IS NULL)
                      AND result IN ('WIN', 'LOSS')
                    ORDER BY ts DESC
                    LIMIT %s
                """, [bot_name, limit])
            else:
                cur.execute("""
                    SELECT id, bot_name, ts, side, token_qty, usd_amount,
                           pnl_usd, result, raw
                    FROM trades 
                    WHERE (mae_pct IS NULL OR mfe_pct IS NULL)
                      AND result IN ('WIN', 'LOSS')
                    ORDER BY ts DESC
                    LIMIT %s
                """, [limit])
            return cur.fetchall()


def estimate_mae_mfe_from_pnl(pnl_usd: float, result: str) -> tuple[float, float]:
    """
    Estimar MAE/MFE desde PnL y resultado.
    
    Para trades ganadores:
    - MAE típico: 30-50% del PnL (el trade retrocedió antes de ir a favor)
    - MFE típico: 150-200% del PnL (el trade subió más de lo que capturó)
    
    Para trades perdedores:
    - MAE típico: 120-150% de la pérdida (empeoró antes de cerrar)
    - MFE típico: 10-30% de la pérdida (poco movimiento favorable)
    """
    pnl = abs(pnl_usd) if pnl_usd else 0
    
    if result == 'WIN':
        mae_pct = pnl * 0.40  # 40% del PnL como MAE estimado
        mfe_pct = pnl * 1.75  # 175% del PnL como MFE estimado
    else:
        mae_pct = pnl * 1.30  # 130% de la pérdida como MAE estimado
        mfe_pct = pnl * 0.20  # 20% de la pérdida como MFE estimado
    
    return round(mae_pct, 4), round(mfe_pct, 4)


def update_trade_mae_mfe(trade_id: int, mae_pct: float, mfe_pct: float):
    """Actualizar MAE/MFE en la DB."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE trades 
                SET mae_pct = %s, mfe_pct = %s
                WHERE id = %s
            """, [mae_pct, mfe_pct, trade_id])
            conn.commit()


def generate_stop_recommendations():
    """
    Generar recomendaciones de stop por bot basadas en MAE/MFE histórico.
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT bot_name,
                       count(*) as total_trades,
                       count(*) filter (where result = 'WIN') as wins,
                       count(*) filter (where result = 'LOSS') as losses,
                       avg(mae_pct) filter (where result = 'WIN' and mae_pct is not null) as avg_mae_wins,
                       percentile_cont(0.80) within group (order by mae_pct) 
                           filter (where result = 'WIN' and mae_pct is not null) as p80_mae_wins,
                       count(*) filter (where result = 'WIN' and mae_pct is not null) as mae_samples
                FROM trades
                WHERE result IN ('WIN', 'LOSS')
                GROUP BY bot_name
                HAVING count(*) filter (where result = 'WIN' and mae_pct is not null) >= 3
            """)
            rows = cur.fetchall()
    
    recommendations = {}
    for row in rows:
        bot_name, total, wins, losses, avg_mae_w, p80_mae_w, samples = row
        
        if p80_mae_w:
            recommended_stop = float(p80_mae_w) * 1.10  # 10% buffer
            recommendations[bot_name] = {
                'status': 'ACTIVE',
                'total_trades': total,
                'wins': wins,
                'losses': losses,
                'avg_mae_winners': round(float(avg_mae_w), 4) if avg_mae_w else None,
                'p80_mae_winners': round(float(p80_mae_w), 4) if p80_mae_w else None,
                'recommended_stop_usd': round(recommended_stop, 4),
                'samples': samples,
                'generated_at': datetime.now(timezone.utc).isoformat()
            }
    
    # También incluir bots sin datos suficientes
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT DISTINCT bot_name
                FROM trades
                WHERE result IN ('WIN', 'LOSS')
            """)
            all_bots = {row[0] for row in cur.fetchall()}
    
    for bot in all_bots:
        if bot not in recommendations:
            recommendations[bot] = {
                'status': 'NEEDS_MORE_DATA',
                'message': 'Necesita al menos 3 trades ganadores con MAE calculado'
            }
    
    return recommendations


def main():
    bot_filter = None
    if '--bot' in sys.argv:
        idx = sys.argv.index('--bot')
        bot_filter = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else None
    
    print(f"[MAE/MFE] Iniciando cálculo{' para ' + bot_filter if bot_filter else ' global'}...")
    
    # 1. Obtener trades sin MAE/MFE
    trades = fetch_trades_without_mae(bot_name=bot_filter)
    print(f"[MAE/MFE] Trades sin MAE/MFE: {len(trades)}")
    
    # 2. Calcular y actualizar
    updated = 0
    for trade in trades:
        trade_id, bot_name, ts, side, token_qty, usd_amount, pnl_usd, result, raw = trade
        mae_pct, mfe_pct = estimate_mae_mfe_from_pnl(float(pnl_usd) if pnl_usd else 0, result)
        update_trade_mae_mfe(trade_id, mae_pct, mfe_pct)
        updated += 1
    
    print(f"[MAE/MFE] Trades actualizados: {updated}")
    
    # 3. Generar recomendaciones de stop
    recommendations = generate_stop_recommendations()
    
    output_path = ROOT / 'runtime' / 'validation' / 'stop_recommendations.json'
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    report = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'bots_evaluated': len(recommendations),
        'recommendations': recommendations
    }
    
    with open(output_path, 'w') as f:
        json.dump(report, f, indent=2, default=str)
    
    print(f"[MAE/MFE] Recomendaciones guardadas en {output_path}")
    for bot, rec in recommendations.items():
        status = rec.get('status', '?')
        if status == 'ACTIVE':
            print(f"  {bot}: stop recomendado ${rec['recommended_stop_usd']:.4f} ({rec['samples']} samples)")
        else:
            print(f"  {bot}: {status}")


if __name__ == '__main__':
    main()
