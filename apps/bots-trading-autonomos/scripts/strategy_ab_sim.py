#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
DB_URL = os.getenv('DATABASE_URL', 'postgresql:///bots_dashboard')
PYTHON = str(ROOT / '.venv/bin/python')


def merge_patch(base: dict, patch: dict) -> dict:
    out = dict(base)
    out.update(patch)
    return out


def run_sim(script_path: Path, input_path: Path, config: dict, label: str):
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    out_dir = ROOT / 'runtime' / 'polymarket' / 'runs' / f'ab_{label}_{run_id}'
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as tf:
        json.dump(config, tf)
        cfg_path = tf.name
    cmd = [
        PYTHON,
        str(script_path),
        '--input', str(input_path),
        '--config', cfg_path,
        '--output-dir', str(out_dir),
    ]
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    finally:
        Path(cfg_path).unlink(missing_ok=True)
    if cp.returncode != 0:
        raise RuntimeError(cp.stderr[-700:])
    summary_path = out_dir / 'summary.json'
    if summary_path.exists():
        return json.loads(summary_path.read_text())
    raw = cp.stdout.strip()
    start = raw.find('{')
    if start >= 0:
        return json.loads(raw[start:])
    raise RuntimeError(f'No summary.json ni JSON parseable para {label}')


def profile_specs() -> list[dict]:
    return [
        {
            'bot_name': 'xrp_grid',
            'script': ROOT / 'xrp_grid_bot.py',
            'input': ROOT / 'runtime' / 'live' / 'XRPUSDT_5m.csv',
            'config': ROOT / 'xrp_grid_config.json',
            'candidate_patch': {'risk_per_trade_pct': 0.105},
            'notes': 'A/B grid: +5% risk_per_trade_pct paper-only',
        },
        {
            'bot_name': 'bnb_grid',
            'script': ROOT / 'xrp_grid_bot.py',
            'input': ROOT / 'runtime' / 'live' / 'BNBUSDC_5m.csv',
            'config': ROOT / 'bnb_grid_config.json',
            'candidate_patch': {'risk_per_trade_pct': 0.105},
            'notes': 'A/B grid: +5% risk_per_trade_pct paper-only',
        },
        {
            'bot_name': 'fabian_spot_long',
            'script': ROOT / 'fabian_pullback_bot.py',
            'input': ROOT / 'runtime' / 'live' / 'SOLUSDT_5m.csv',
            'config': ROOT / 'fabian_spot_long_config.json',
            'candidate_patch': {'max_trades_per_day': 5, 'force_body_multiplier': 1.0, 'atr_sl_min_mult': 1.75},
            'notes': 'A/B fabian: tighten entries + lower frequency',
        },
        {
            'bot_name': 'kevin_davey',
            'script': ROOT / 'kevin_davey_bot.py',
            'input': ROOT / 'runtime' / 'live' / 'BNBUSDC_4h.csv',
            'config': ROOT / 'kevin_davey_config.json',
            'candidate_patch': {'ema_period': 20, 'atr_period': 28, 'atr_sl_mult': 2.5, 'rr': 1.25, 'symbol': 'BNBUSDC'},
            'notes': 'A/B KevinDavey: tuned on BNBUSDC 4h for better WR/DD than BTCUSDT 4h',
        },
    ]


def summarize(result: dict) -> dict:
    return {
        'pnl': float(result.get('total_pnl', 0) or 0),
        'win_rate': float(result.get('win_rate_percent', result.get('win_rate_pct', 0)) or 0),
        'trades': int(result.get('total_trades', 0) or 0),
        'max_drawdown': float(result.get('max_drawdown_percent', 0) or 0),
    }


def main():
    outputs = []
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        conn.execute((ROOT / 'sql/schema.sql').read_text())
        for spec in profile_specs():
            if not spec['input'].exists():
                outputs.append({'bot_name': spec['bot_name'], 'ok': False, 'reason': f'missing input: {spec["input"]}'})
                continue
            base = json.loads(spec['config'].read_text())
            candidate = merge_patch(base, spec['candidate_patch'])
            baseline_result = run_sim(spec['script'], spec['input'], base, f'{spec["bot_name"]}_baseline')
            candidate_result = run_sim(spec['script'], spec['input'], candidate, f'{spec["bot_name"]}_candidate')
            b = summarize(baseline_result)
            c = summarize(candidate_result)
            conn.execute(
                '''insert into strategy_ab_tests(
                       bot_name, baseline_pnl, candidate_pnl, baseline_win_rate, candidate_win_rate,
                       baseline_trades, candidate_trades, baseline_max_drawdown, candidate_max_drawdown,
                       delta_pnl, config_patch, notes
                   ) values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s)''',
                [
                    spec['bot_name'], b['pnl'], c['pnl'], b['win_rate'], c['win_rate'],
                    b['trades'], c['trades'], b['max_drawdown'], c['max_drawdown'],
                    c['pnl'] - b['pnl'], json.dumps(spec['candidate_patch']), spec['notes']
                ]
            )
            outputs.append({
                'bot_name': spec['bot_name'],
                'ok': True,
                'baseline': baseline_result,
                'candidate': candidate_result,
                'candidate_patch': spec['candidate_patch'],
            })

    print(json.dumps({'ok': True, 'items': outputs}, indent=2, ensure_ascii=False))

if __name__=='__main__':
    main()
