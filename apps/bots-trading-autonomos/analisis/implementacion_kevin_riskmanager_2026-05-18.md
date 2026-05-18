# Implementacion KevinDaveyBot + RiskManager - 2026-05-18

Documento espejo del vault de Obsidian:
`/Users/mimo13/AgentHub/HermesAgent/Projects/Implementacion_KevinDavey_RiskManager_2026-05-18.md`

## Commits

- `75cb5df feat: add Kevin Davey sandbox bot`
- `1831965 feat: harden orchestrator risk controls`

## Cambios

1. `KevinDaveyBot` creado como breakout mecanico sandbox sobre `BNBUSDC` 4H.
2. Orquestador endurecido con filtro higher-timeframe 4H.
3. RiskManager centralizado con limites de posiciones, exposicion, riesgo por trade, riesgo agregado y stop-loss requerido.
4. Dashboard/API ampliados con endpoints de roadmap operativo.

## Smoke test KevinDaveyBot

- final_balance: 102.99
- total_pnl: +2.99
- total_trades: 8
- wins/losses: 7/1
- win_rate: 87.5%
- max_drawdown: 0.4531%

## Verificacion RiskManager

`scripts/risk_manager.py` genero estado correctamente y el orquestador expuso `higher_timeframe` + `risk_manager`.

Hallazgo actual: 2 operaciones abiertas de `bnb_grid` sin SL explicito en raw. Revisar si es excepcion esperada por diseno grid o falta de control real.

## Siguiente paso

Mantener Kevin en sandbox, alimentar feeds 4H en cada ciclo y no promover sin OOS + walk-forward + costes.

