# Roadmap operativo 2026: salto de calidad para bots-trading-autonomos

Fecha: 2026-05-18  
Contexto: completar y formalizar el roadmap truncado de Sherlock.  
Ambito: sistema paper actual con camino controlado a live futuro.  
Nota: analisis tecnico-operativo, no asesoramiento financiero.

## Principio rector

Lo util no es "meter IA para que opere sola".  
Lo util es construir una capa de inteligencia y control alrededor del sistema:

1. Mejor seleccion de oportunidades.
2. Lectura robusta de regimen de mercado.
3. Riesgo cross-bot con limites duros.
4. Validacion cuantitativa continua para separar edge de ruido.

Lo inaceptable:

1. LLM firmando operaciones.
2. Secretos sensibles en memoria de agentes.
3. Promocion a live sin evidencia OOS + walk-forward + costes reales.
4. Dependencia de una sola estrategia o un solo bot.

## Objetivo de negocio

Mejorar retorno ajustado por riesgo con capital pequeno (100 EUR por bot en paper) sin aumentar fragilidad operativa.

Targets iniciales (90 dias):

1. Reducir drawdown maximo de portfolio al menos 25%.
2. Mejorar profit factor agregado por encima de 1.25.
3. Mantener degradacion mensual controlada (estabilidad > 0.55).
4. Tener trazabilidad completa: por que se opero, por que se pauso y por que se promovio/degrado un bot.

---

## Fase 1 - Auditoria de resultados reales (prioridad maxima)

Sin telemetria buena, cualquier mejora es intuicion.

### Acciones

1. Consolidar metricas por bot:
- PnL diario/semanal/mensual
- win rate
- expectancy
- profit factor
- max drawdown
- Sharpe/Sortino
- exposicion media
- duracion media de trade
- coste estimado de fees/slippage

2. Etiquetar cada trade por regimen:
- bull trend
- bear trend
- range
- high volatility
- low liquidity
- macro shock (si aplica)

3. Crear ranking semanal con decision automatica sugerida:
- KEEP
- REDUCE_SIZE
- PAPER_ONLY
- PAUSE
- RETIRE

### Entregables

1. Tabla bot_performance_daily.
2. Tabla bot_performance_regime.
3. Vista dashboard Bot Health.
4. Informe semanal automatico (reports/weekly_bot_health.md).

### Gate de salida

1. 14 dias de datos consistentes sin huecos.
2. Metricas reconciliadas entre DB, collector y dashboard (<1% discrepancia).
3. Ranking semanal ejecutable por el orquestador.

---

## Fase 2 - Capa de regimen de mercado

El orquestador debe activar bots solo donde tienen ventaja estadistica.

### Senales minimas

1. Tendencia BTC/ETH:
- EMA 20/50/200
- ADX
- estructura HH/HL o LH/LL

2. Volatilidad:
- ATR relativo
- realized volatility
- funding/open interest (si hay fuente fiable)

3. Liquidez:
- volumen real
- spread
- profundidad de libro

4. Sentimiento/macroriesgo:
- fear/greed
- dominancia BTC
- shocks de noticias (heuristico)

### Reglas iniciales

1. Trend-following solo con tendencia confirmada.
2. Mean-reversion solo en lateralidad + volatilidad contenida.
3. Pullback solo si la tendencia superior sigue intacta.
4. Pausa global si caos: volatilidad extrema + spread alto + liquidez degradada.

### Entregables

1. market_regime.py.
2. Score diario:
- bull_trend
- bear_trend
- range
- high_volatility
- risk_off

3. Panel dashboard con explicacion por bot:
- motivo de activacion
- motivo de pausa
- senales que fallaron

### Gate de salida

1. Backfill de al menos 90 dias.
2. Coherencia de etiquetas de regimen > 80% vs reglas definidas.
3. Integracion con orquestador sin romper flujos actuales.

---

## Fase 3 - Opportunity Scoring comun

Toda entrada pasa por un filtro comun antes de ejecutarse.

### Score 0-100

1. 25 puntos: alineacion con regimen.
2. 20 puntos: momentum/estructura tecnica.
3. 15 puntos: liquidez y spread.
4. 15 puntos: relacion riesgo/beneficio.
5. 10 puntos: correlacion con posiciones abiertas.
6. 10 puntos: volatilidad favorable.
7. 5 puntos: confirmacion externa (macro/noticias/on-chain si disponible).

### Regla de ejecucion

1. score < 55: no operar.
2. 55-70: paper o tamano minimo.
3. 70-85: tamano normal.
4. >85: tamano ampliado, siempre dentro de limites globales.

### Entregables

1. opportunity_scorer.py.
2. Log explicable por trade:
- subscore por bloque
- score final
- razon de bloqueo/aprobacion

3. Re-evaluacion historica sobre trades cerrados.

### Gate de salida

1. Mejora de expectancy en cohortes con score alto.
2. Menor tasa de entradas de baja calidad.
3. Tiempos de scoring compatibles con ejecucion (sin latencia critica).

---

## Fase 4 - Risk Manager cross-bot (mayor impacto esperado)

El riesgo se controla a nivel portfolio, no solo por bot.

### Controles obligatorios

1. Maxima perdida diaria global.
2. Maxima perdida semanal global.
3. Maxima exposicion por activo.
4. Maxima correlacion agregada entre bots.
5. Maximo numero de posiciones simultaneas.
6. Kill switch por drawdown.
7. Cooldown tras racha de perdidas.
8. Reduccion dinamica de size con volatilidad alta.

### Reglas base recomendadas (paper inicial)

1. Si portfolio cae mas de X% diario: bloquear nuevas entradas.
2. Si un bot entra en drawdown anormal: degradar a PAPER_ONLY.
3. Si tres bots intentan misma exposicion direccional: consolidar o bloquear duplicados.
4. Si spread/latencia API supera umbral: modo defensivo automatico.

### Entregables

1. risk_manager.py.
2. Tabla risk_events.
3. Panel dashboard Risk State.
4. Alertas Telegram para eventos criticos.

### Gate de salida

1. Simulacion de incidentes superada (kill switch, degradacion, cooldown).
2. Cero violaciones silenciosas de limites.
3. Evidencia de reduccion de varianza de resultados.

---

## Fase 5 - IA util: analista, no trader autonomo

IA como capa de investigacion y soporte de decision, no ejecutor ciego.

### Casos de uso validos

1. Resumen diario de mercado y contexto de riesgo.
2. Generacion de hipotesis de estrategia para sandbox.
3. Deteccion de anomalias en performance y comportamiento del bot.
4. Explicaciones legibles de decisiones del orquestador.
5. Priorizacion de experimentos con datos historicos.

### Casos prohibidos

1. IA enviando ordenes sin reglas deterministas previas.
2. IA ignorando limites del Risk Manager.
3. IA con acceso a secretos operativos innecesarios.
4. Auto-promocion a live sin gates cuantitativos.

### Entregables

1. ai_analyst.py o modulo de soporte en orquestador.
2. Informe diario automatico:
- contexto macro
- cambios de regimen
- alertas de degradacion
- sugerencias de tests

3. Registro de trazabilidad de sugerencias IA vs resultado real.

### Gate de salida

1. Las sugerencias IA mejoran la priorizacion de tests.
2. No hay dependencia operativa critica del modelo.
3. Explicaciones auditables, no caja negra.

---

## Fase 6 - Incubadora cuantitativa de estrategias

Pipeline continuo para crear, validar y matar estrategias rapido.

### Flujo estandar

1. Idea -> especificacion de hipotesis.
2. Backtest con costes y slippage.
3. OOS + walk-forward.
4. Sandbox paper con capital minimo.
5. Promocion gradual segun score robusto.
6. Degradacion/retirada automatica por deterioro.

### Metricas minimas de promocion

1. profit_factor >= 1.20.
2. max_drawdown <= umbral por estilo.
3. stability_score >= 0.55.
4. Muestra minima de trades cerrados.
5. Correlacion aceptable con portfolio actual.

### Entregables

1. strategy_registry.json con estado por estrategia.
2. validation_runs con historico reproducible.
3. Script de promocion/degradacion con gates explicitos.

---

## Fase 7 - Ejecucion y operacion fiable

Sin ejecucion fiable, el edge estadistico no sirve.

### Acciones

1. Medir slippage real por par y franja horaria.
2. Medir latencia de API y errores por endpoint.
3. Definir fallback cuando hay fallo de datos/ejecucion.
4. Simular fallos de red/DB/API en entorno controlado.
5. Endurecer arranque/recovery de servicios.

### Entregables

1. execution_health table.
2. Dashboard Execution Quality.
3. Playbook de incidentes y recovery.

---

## Fase 8 - Gobierno, calendario y cadencia

### Cadencia operativa

1. Diario:
- chequeo Risk State
- verificacion de integridad de datos
- resumen corto de regimen y decisiones

2. Semanal:
- ranking de bots
- decisiones keep/pause/retire
- revision de experimentos de incubadora

3. Mensual:
- recalibracion de umbrales
- limpieza de estrategias degradadas
- revision de objetivos trimestrales

### Reparto temporal sugerido (8 semanas)

1. Semana 1-2: Fase 1 completa.
2. Semana 2-3: Fase 2 (regimen) integrada.
3. Semana 3-4: Fase 3 (scorer) en paper.
4. Semana 4-5: Fase 4 (risk manager) con simulaciones.
5. Semana 5-6: Fase 5 (IA analista) + reportes.
6. Semana 6-8: Fase 6-7 (incubadora + ejecucion).
7. Semana 8: auditoria global y plan de siguiente ciclo.

---

## Backlog inmediato (acciones concretas)

1. Crear tablas nuevas:
- bot_performance_daily
- bot_performance_regime
- risk_events
- execution_health

2. Implementar modulos:
- market_regime.py
- opportunity_scorer.py
- risk_manager.py

3. Anadir vistas dashboard:
- Bot Health
- Risk State
- Execution Quality

4. Activar reporte semanal automatico con decisiones por bot.
5. Definir umbrales iniciales versionados en config (orchestrator_config.json).

---

## Criterio de exito del roadmap

El roadmap se considera exitoso si, tras 8-12 semanas en paper:

1. Aumenta el retorno ajustado por riesgo.
2. Disminuyen drawdowns severos y perdidas por sobreexposicion.
3. El sistema explica cada decision con logs auditables.
4. Las promociones/degradaciones de bots se basan en evidencia, no intuicion.
5. El paso a live, si se decide, se hace por gates cuantitativos y con riesgo controlado.
