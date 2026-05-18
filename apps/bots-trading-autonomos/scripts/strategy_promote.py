#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg

DB_URL = os.getenv('DATABASE_URL', 'postgresql:///bots_dashboard')
ROOT = Path(__file__).resolve().parents[1]
TARGET_BOTS = ('xrp_grid', 'bnb_grid', 'fabian_spot_long', 'kevin_davey')

MIN_DELTA_PNL = 0.20
MIN_CANDIDATE_WR = 50.0
MAX_WR_DROP = 2.0
MIN_BASELINE_TRADES = 5


def decide(row: tuple) -> tuple[str, str]:
    _, bot_name, delta_pnl, cwr, bwr, btr, ctr, bdd, cdd, _ = row
    delta_pnl = float(delta_pnl or 0)
    cwr = float(cwr or 0)
    bwr = float(bwr or 0)
    btr = int(btr or 0)
    ctr = int(ctr or 0)
    bdd = float(bdd or 0)
    cdd = float(cdd or 0)

    if btr < MIN_BASELINE_TRADES or ctr < max(1, int(btr * 0.8)):
        return 'hold', f'{bot_name}: muestra insuficiente (baseline={btr}, candidate={ctr})'
    if delta_pnl < MIN_DELTA_PNL:
        return 'hold', f'{bot_name}: delta_pnl insuficiente ({delta_pnl:.2f})'
    if cwr < MIN_CANDIDATE_WR or cwr < (bwr - MAX_WR_DROP):
        return 'hold', f'{bot_name}: win rate candidata débil ({cwr:.2f}% vs {bwr:.2f}%)'
    if cdd > max(bdd * 1.15, bdd + 0.25):
        return 'hold', f'{bot_name}: drawdown empeora ({cdd:.2f}% vs {bdd:.2f}%)'
    return 'promote_candidate_paper_review', f'{bot_name}: mejora válida paper-only (delta_pnl={delta_pnl:.2f}, cwr={cwr:.2f}%, dd={cdd:.2f}%)'


def main():
    decisions = []
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        conn.execute((ROOT / 'sql' / 'schema.sql').read_text())
        rows = conn.execute('''
          select distinct on (bot_name)
                 id, bot_name, delta_pnl, candidate_win_rate, baseline_win_rate,
                 baseline_trades, candidate_trades, baseline_max_drawdown, candidate_max_drawdown, config_patch
          from strategy_ab_tests
          where ts >= now() - interval '1 day'
            and bot_name = any(%s)
          order by bot_name, ts desc
        ''', [list(TARGET_BOTS)]).fetchall()

        if not rows:
            conn.execute('''insert into strategy_promotions(bot_name, decision, reason, applied)
                            values('system','hold','No hay A/B tests previos',false)''')
            print(json.dumps({'ok': True, 'items': []}))
            return

        for row in rows:
            ab_id, bot_name, *_rest, patch = row
            decision, reason = decide(row)
            conn.execute('''
              insert into strategy_promotions(bot_name, decision, reason, ab_test_id, proposed_patch, applied)
              values(%s,%s,%s,%s,%s::jsonb,false)
            ''', [bot_name, decision, reason, ab_id, json.dumps(patch or {})])
            decisions.append({'bot_name': bot_name, 'decision': decision, 'reason': reason})

    print(json.dumps({'ok': True, 'items': decisions}, ensure_ascii=False))


if __name__=='__main__':
    main()
