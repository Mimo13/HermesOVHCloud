#!/usr/bin/env python3
"""
Fundamental/Onchain Score — Filtro de calidad de activos para universos de bots.

Evalúa la calidad fundamental de un activo antes de permitir que los bots operen.
Inspirado en los criterios de Vitalik (seguridad, descentralización, escalabilidad)
y Satoshi (escasez, resistencia a censura, liquidez).

Uso:
  .venv/bin/python scripts/fundamental_score.py [--symbol BTC]

Salida:
  - runtime/validation/fundamental_scores.json
"""

import json
import os
import sys
from pathlib import Path
from datetime import datetime, timezone

PROJECT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_DIR))

# Scoring weights
WEIGHTS = {
    'liquidity': 25,        # Volumen diario, depth
    'market_cap': 20,       # Capitalización de mercado
    'age_security': 15,     # Antigüedad del protocolo, auditorías
    'decentralization': 15, # Distribución de validadores/gobernanza
    'narrative': 10,        # Tesis estructural (escasez, utilidad)
    'risk_factors': 15,     # Hacks, unlocks, concentración
}

# Umbrales mínimos para operar
MIN_SCORE_TO_OPERATE = 60
MIN_SCORE_FOR_FULL_SIZE = 75


def score_asset(symbol: str) -> dict:
    """
    Calcular score fundamental de un activo.
    
    Retorna score 0-100 con desglose por categoría.
    """
    result = {
        'symbol': symbol,
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'score': 0,
        'breakdown': {},
        'recommendation': 'BLOCK',
        'reasons': []
    }
    
    # Datos conocidos para los principales activos
    asset_data = _get_asset_data(symbol)
    
    if not asset_data:
        result['reasons'].append('No fundamental data available')
        return result
    
    # 1. Liquidity score (0-25)
    liquidity_score = _score_liquidity(asset_data)
    result['breakdown']['liquidity'] = liquidity_score
    
    # 2. Market cap score (0-20)
    mcap_score = _score_market_cap(asset_data)
    result['breakdown']['market_cap'] = mcap_score
    
    # 3. Age & security score (0-15)
    age_score = _score_age_security(asset_data)
    result['breakdown']['age_security'] = age_score
    
    # 4. Decentralization score (0-15)
    decentral_score = _score_decentralization(asset_data)
    result['breakdown']['decentralization'] = decentral_score
    
    # 5. Narrative score (0-10)
    narrative_score = _score_narrative(asset_data)
    result['breakdown']['narrative'] = narrative_score
    
    # 6. Risk factors (0-15, invertido: menos riesgo = más score)
    risk_score = _score_risk_factors(asset_data)
    result['breakdown']['risk_factors'] = risk_score
    
    # Total
    total = sum(result['breakdown'].values())
    result['score'] = min(100, total)
    
    # Recomendación
    if result['score'] >= MIN_SCORE_FOR_FULL_SIZE:
        result['recommendation'] = 'FULL_SIZE'
    elif result['score'] >= MIN_SCORE_TO_OPERATE:
        result['recommendation'] = 'REDUCED_SIZE'
    else:
        result['recommendation'] = 'BLOCK'
        result['reasons'].append(f'Score {result["score"]} < minimum {MIN_SCORE_TO_OPERATE}')
    
    return result


def _get_asset_data(symbol: str) -> dict | None:
    """Obtener datos fundamentales de un activo."""
    # Base de datos simplificada de activos conocidos
    # En producción, esto consultaría APIs externas (CoinGecko, Glassnode, etc.)
    assets = {
        'BTC': {
            'name': 'Bitcoin',
            'market_cap_rank': 1,
            'daily_volume_usd': 25_000_000_000,
            'age_years': 17,
            'has_audits': True,
            'validator_count': 15000,
            'narrative': 'digital_gold',
            'major_hacks': 0,
            'unlock_risk': 'low',
            'concentration_risk': 'low',
        },
        'ETH': {
            'name': 'Ethereum',
            'market_cap_rank': 2,
            'daily_volume_usd': 12_000_000_000,
            'age_years': 9,
            'has_audits': True,
            'validator_count': 800000,
            'narrative': 'smart_contract_platform',
            'major_hacks': 0,  # El DAO hack fue en 2016, no reciente
            'unlock_risk': 'low',
            'concentration_risk': 'low',
        },
        'SOL': {
            'name': 'Solana',
            'market_cap_rank': 5,
            'daily_volume_usd': 2_000_000_000,
            'age_years': 5,
            'has_audits': True,
            'validator_count': 1500,
            'narrative': 'high_throughput_l1',
            'major_hacks': 2,  # Wormhole, etc.
            'unlock_risk': 'medium',
            'concentration_risk': 'medium',
        },
        'BNB': {
            'name': 'BNB',
            'market_cap_rank': 3,
            'daily_volume_usd': 1_500_000_000,
            'age_years': 7,
            'has_audits': True,
            'validator_count': 44,  # PoSA, pocos validadores
            'narrative': 'exchange_token',
            'major_hacks': 1,  # BSC bridge hack
            'unlock_risk': 'low',
            'concentration_risk': 'high',  # Binance controla mucho
        },
        'XRP': {
            'name': 'XRP',
            'market_cap_rank': 4,
            'daily_volume_usd': 1_000_000_000,
            'age_years': 13,
            'has_audits': True,
            'validator_count': 150,
            'narrative': 'cross_border_payments',
            'major_hacks': 0,
            'unlock_risk': 'medium',  # Escrow unlocks
            'concentration_risk': 'medium',  # Ripple Labs
        },
    }
    
    # Buscar por símbolo base (sin USDT/USDC suffix)
    base_symbol = symbol.replace('USDT', '').replace('USDC', '').replace('BUSD', '')
    return assets.get(base_symbol)


def _score_liquidity(data: dict) -> int:
    """Score de liquidez (0-25)."""
    volume = data.get('daily_volume_usd', 0)
    if volume > 10_000_000_000:
        return 25
    elif volume > 5_000_000_000:
        return 20
    elif volume > 1_000_000_000:
        return 15
    elif volume > 500_000_000:
        return 10
    else:
        return 5


def _score_market_cap(data: dict) -> int:
    """Score por capitalización de mercado (0-20)."""
    rank = data.get('market_cap_rank', 999)
    if rank <= 3:
        return 20
    elif rank <= 10:
        return 15
    elif rank <= 25:
        return 10
    elif rank <= 50:
        return 5
    else:
        return 2


def _score_age_security(data: dict) -> int:
    """Score por antigüedad y seguridad (0-15)."""
    age = data.get('age_years', 0)
    audits = data.get('has_audits', False)
    hacks = data.get('major_hacks', 0)
    
    score = 0
    if age > 10:
        score += 8
    elif age > 5:
        score += 6
    elif age > 2:
        score += 4
    else:
        score += 2
    
    if audits:
        score += 4
    
    if hacks == 0:
        score += 3
    elif hacks <= 1:
        score += 1
    else:
        score -= 2
    
    return max(0, min(15, score))


def _score_decentralization(data: dict) -> int:
    """Score por descentralización (0-15)."""
    validators = data.get('validator_count', 0)
    concentration = data.get('concentration_risk', 'high')
    
    score = 0
    if validators > 10000:
        score += 10
    elif validators > 1000:
        score += 7
    elif validators > 100:
        score += 4
    else:
        score += 2
    
    if concentration == 'low':
        score += 5
    elif concentration == 'medium':
        score += 2
    
    return min(15, score)


def _score_narrative(data: dict) -> int:
    """Score por tesis estructural (0-10)."""
    narrative = data.get('narrative', '')
    
    strong_narratives = ['digital_gold', 'smart_contract_platform']
    medium_narratives = ['cross_border_payments', 'high_throughput_l1']
    weak_narratives = ['exchange_token', 'meme', 'unknown']
    
    if narrative in strong_narratives:
        return 10
    elif narrative in medium_narratives:
        return 7
    elif narrative in weak_narratives:
        return 4
    else:
        return 5


def _score_risk_factors(data: dict) -> int:
    """Score por factores de riesgo (0-15, invertido)."""
    unlock = data.get('unlock_risk', 'high')
    concentration = data.get('concentration_risk', 'high')
    hacks = data.get('major_hacks', 0)
    
    score = 15  # Start perfect, deduct for risks
    
    if unlock == 'high':
        score -= 5
    elif unlock == 'medium':
        score -= 2
    
    if concentration == 'high':
        score -= 5
    elif concentration == 'medium':
        score -= 2
    
    score -= hacks * 2
    
    return max(0, score)


def main():
    symbols = ['BTC', 'ETH', 'SOL', 'BNB', 'XRP']
    
    if '--symbol' in sys.argv:
        idx = sys.argv.index('--symbol')
        symbols = [sys.argv[idx + 1]] if idx + 1 < len(sys.argv) else symbols
    
    print(f"[FUND] Calculando scores fundamentales...")
    
    results = {}
    for symbol in symbols:
        result = score_asset(symbol)
        results[symbol] = result
        print(f"  {symbol}: {result['score']}/100 → {result['recommendation']}")
    
    output_path = PROJECT_DIR / 'runtime' / 'validation' / 'fundamental_scores.json'
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    report = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'assets': results,
        'thresholds': {
            'min_to_operate': MIN_SCORE_TO_OPERATE,
            'min_for_full_size': MIN_SCORE_FOR_FULL_SIZE,
        }
    }
    
    with open(output_path, 'w') as f:
        json.dump(report, f, indent=2, default=str)
    
    print(f"[FUND] Scores guardados en {output_path}")


if __name__ == '__main__':
    main()
