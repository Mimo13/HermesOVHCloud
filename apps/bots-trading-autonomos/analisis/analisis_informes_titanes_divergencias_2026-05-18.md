# Análisis de Informes - Titanes Traders y Divergencias
## 2026-05-18 | Reacher

---

## 1. Informe Titanes Traders (Sherlock)

### Lo que YA tenemos implementado
- ✅ Walk-forward eval (`walkforward_eval.py`)
- ✅ Strategy validation con gates OOS (`strategy_validation.py`)
- ✅ Orchestrator con `promotion_gate` y `validation_gate`
- ✅ MAE/MFE report (`mae_mfe_stop_report.py`)
- ✅ Bots por estilo: pullback, trend, grid, breakout, reversion, session sweep
- ✅ Risk manager cross-bot

### Lo que FALTA implementar (según el informe)

#### P0 - Alto impacto, rápido
1. **MAE/MFE logging real por trade**
   - El reporte existe pero los bots no registran MAE/MFE durante la vida del trade
   - Necesario: instrumentar cada bot/runner para calcular excursión adversa/favorable
   - Tabla auxiliar: `mae_pct`, `mfe_pct`, `mae_atr`, `mfe_atr`, `entry_regime`, `entry_volatility_pct`

2. **Correlación entre bots**
   - Medir correlación de PnL diario/semanal por bot
   - Penalizar bots que ganan/pierden al mismo tiempo
   - Cap conjunto si correlación > 0.70

3. **Promotion gate más exigente**
   - Nivel actual (paper exploratorio): `min_oos_trades=12`, `profit_factor=1.1`, `max_drawdown_pct=8.0`
   - Nivel nuevo (promoción real): `min_oos_trades=30`, `profit_factor=1.20`, `max_drawdown_pct=6.0`, `stability_score>=60`

#### P1 - Incubadora cuantitativa
4. **Quant Strategy Incubator**
   - Formato `strategies/*.json` con declaración completa de cada tesis
   - Runner de backtest común
   - Resultados en `runtime/strategy/incubator_report.json`
   - Gate: Monte Carlo de orden de trades + sensibilidad de parámetros + penalización por complejidad

5. **Allocation Engine (portfolio manager)**
   - No solo RUN/PAUSE, sino `capital_weight` por bot
   - Score: `0.30*oos_expectancy_z + 0.20*PF_z + 0.20*stability - 0.15*DD_penalty - 0.10*correlation_penalty - 0.05*recent_degradation`
   - Reglas: ningún bot > 35% capital, test_candidate empieza con 5-10%, max cambio por ciclo 10-15%

6. **Filtro de liquidez/spread/slippage antes de RUN**
   - Spread medio < umbral
   - Orderbook depth suficiente para el size
   - Fee model incluido en backtest
   - Slippage estimado por par y sesión

#### P2 - Nuevos bots
7. **Bot Saylor: acumulación BTC/ETH tipo treasury**
   - DCA base semanal/diárico pequeño
   - DCA extra si precio bajo SMA50 pero sobre SMA200, o caída 10-20% sin ruptura estructural
   - Pausa si BTC bajo SMA200 + pendiente negativa, o DD cartera > límite
   - Solo spot/paper, no leverage

8. **Bot momentum post-compresión**
   - Detectar compresión: BB Width o ATR percentil bajo
   - Confirmar breakout con volumen y cierre por encima de rango
   - Evitar si funding extremadamente positivo
   - Stop por ATR/MAE, salida parcial en 1R + trailing en 2R

9. **Fundamental/onchain score para universos**
   - Liquidez CEX, volumen real, unlocks, funding, OI, TVL, actividad onchain
   - Si score fundamental bajo → solo sandbox o size mínimo

#### P3 - Exploratorio
10. **Scraper de leaderboards** (solo para ideas, nunca auto-copy)
11. **Evaluación copytrading paper** (si se puede auditar historico completo)

### Reglas de oro del informe
1. No copiar ROI sin drawdown
2. No copiar leaderboards sin saber supervivencia
3. No optimizar winrate a costa de payoff
4. Separar edge de ejecución
5. Una estrategia = una tesis
6. El stop pertenece a la tesis (stop por MAE/ATR > stop universal)
7. El bot debe saber cuándo NO operar

---

## 2. Divergencias Detectadas (17/05 22:07 UTC)

### Señales operables

| Señal | Par | Dirección | Confianza | Notas |
|---|---|---|---|---|
| XRP Strength | XRP | LONG | 65% | Mejor comportamiento relativo + RSI neutral |
| SOL Weakness | SOL | SHORT | 70% | Peor performer + RSI débil (43) |
| XRP/SOL Pairs | XRP long / SOL short | PAIRS | 60% | Spread trade, neutraliza BTC |
| ETH Rotation | ETH | WATCH | 55% | Bajo rendimiento relativo vs BTC |

### Datos clave
- BTC: $78,237 (-1.69% 100h), RSI 51, volumen decreciente
- ETH: $2,186 (-3.19% 100h), RSI 49, más débil que BTC
- SOL: $86.37 (-8.50% 100h), RSI 43, peor del grupo
- XRP: $1.4183 (-0.55% 100h), RSI 51, **fuerza relativa**

### Correlaciones
- BTC-ETH: 0.92 (ALTA)
- BTC-SOL: 0.87 (ALTA)
- BTC-XRP: 0.78 (MEDIA-ALTA)
- ETH-SOL: 0.88 (ALTA)
- SOL-XRP: 0.72 (MEDIA)

### Outlook
- Escenario bearish (-70% prob técnica): ruptura bajo $77,600 → $76,000-$74,500
- SOL más vulnerable (-10% adicional potencial)
- XRP muestra divergencia positiva (fuerza relativa)

---

## 3. SCRATCH XRP (checks nocturnos)

### Resumen
- Precio estable ~$1.40-1.42 durante la noche
- Sin noticias frescas ni catalizadores
- Sentimiento neutral-bajista a corto plazo
- Volumen bajo (horario nocturno)
- Ley Clarity: sin novedades

### Implicación para bots
- XRP Grid bot: régimen lateral, favorable para grid
- Sin catalizadores inmediatos → no esperar breakout pronto
- Rango $1.38-$1.42 como referencia para grid levels

---

## 4. Plan de acción inmediato

### Esta semana
1. Instrumentar MAE/MFE logging en todos los bots activos
2. Añadir correlación entre bots al orquestador
3. Endurecer promotion_gate a niveles P0
4. Crear allocation engine básico (capital_weight por bot)

### Próxima semana
5. Quant Strategy Incubator con formato JSON
6. Bot Saylor (DCA treasury) en sandbox
7. Bot momentum post-compresión en sandbox
8. Filtro de liquidez/spread pre-RUN

### Backlog
9. Fundamental/onchain score
10. Grid bot con kill switch mejorado (ADX + volatilidad)
11. Scraper leaderboards (solo ideas)
