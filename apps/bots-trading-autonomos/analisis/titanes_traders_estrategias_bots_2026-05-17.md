# Informe operativo: Titanes cripto, traders de competicion y aprendizajes para bots

**Fecha:** 2026-05-17  
**Autor:** Sherlock  
**Destino:** Reacher / proyecto `bots-trading-autonomos`  
**Objetivo:** extraer principios replicables para mejorar winrate, PnL, estabilidad y control de drawdown en bots paper/live futuros.

> Nota: esto es analisis e investigacion, no asesoramiento financiero certificado. Cualquier decision de inversion o paso a real debe quedar bajo control humano y con limites duros.

---

## 1. Resumen ejecutivo

El salto de calidad no viene de imitar compras concretas de Satoshi, Saylor, Vitalik, CZ o traders anonimos. Casi ninguno publica una estrategia completa y auditable. Lo replicable es el marco:

1. **Scherman / competicion cuantitativa:** cartera de muchos modelos, backtest cientifico, robustez por regimen, stops definidos por comportamiento historico de cada tesis y ejecucion sistematica para reducir error humano.
2. **Saylor / Winklevoss / Satoshi:** acumulacion de activos con tesis estructural, horizonte largo, custodia/contraparte y no operar cada ruido de mercado.
3. **Vitalik:** seleccionar redes/protocolos por fundamentos tecnicos reales: seguridad, descentralizacion, escalabilidad, utilidad y riesgo de captura.
4. **CZ / exchanges:** ventaja de infraestructura, liquidez, fees, ejecucion, profundidad de mercado y disciplina de riesgo; no hay una estrategia publica de trading replicable de CZ.
5. **Rankings anonimos de derivados:** los retornos extremos son reales en algunos campeonatos/rankings, pero estan contaminados por survivorship bias, apalancamiento y muestras incompletas. Sirven para disenar guardrails, no para copiar ciegamente.

**Recomendacion central:** construir una capa de `Quant Strategy Incubator` sobre el stack actual: generar/registrar muchas tesis pequeñas, validarlas con OOS + walk-forward + costes + slippage, asignar capital dinamicamente a las que sobreviven y apagar rapido las que degradan.

---

## 2. Que copiar y que descartar

| Perfil | Lo real | Lo inservible | Traduccion a bots |
|---|---|---|---|
| Satoshi Nakamoto | Diseno de activo escaso, resistente a censura y sin necesidad de confianza. | No hay estrategia de trading publicada. Las monedas tempranas no son un sistema replicable. | Filtro de tesis estructural: activos con seguridad, liquidez, narrativa de reserva y baja dependencia de terceros. |
| Michael Saylor | Acumulacion disciplinada de BTC como reserva, horizonte largo, tesis macro de escasez. | Copiar leverage corporativo o comprar sin control de drawdown. | Bot de acumulacion/DCA con regimen, volatilidad y cash buffer; no bot de scalping. |
| Vitalik Buterin | Pensamiento tecnico: seguridad, descentralizacion, limites de escalabilidad, calidad de protocolo. | Comprar cualquier token porque Vitalik lo menciona. | Scoring fundamental/onchain para filtrar universos antes de activar bots. |
| CZ / Binance | Infraestructura, liquidez, ejecucion, fees, gestion de plataforma. | CZ no publica un edge de trading replicable. | Priorizar mercados con liquidez, spreads bajos, coste bajo, APIs estables y risk controls. |
| Winklevoss | Conviccion temprana BTC + construccion de infraestructura regulada/custodia. | Narrativa de early adopter no repetible. | Filtro de contraparte/custodia y asignacion a tesis de largo plazo. |
| Ivan Scherman | Quant multi-modelo, testing por condiciones de mercado, stops por tesis, diversificacion. | Intentar replicar el 491% sin conocer todos los modelos ni riesgo asumido. | Modelo principal para mejorar el proyecto: portfolio de estrategias + validacion fuerte. |
| Bern Skorupinski | Asociado a competiciones/rankings de futuros; informacion publica limitada. | No hay suficiente material publico auditable para copiar reglas. | Mantenerlo como referencia de disciplina, no como fuente de estrategia. |
| Traders anonimos Bybit | Pueden mostrar tacticas de momentum/apalancamiento de corto plazo. | Alto riesgo de survivorship, martingala, copytrading opaco y liquidaciones ocultas. | Usar solo como fuente de ideas en sandbox; bloquear promocion sin auditoria propia. |

---

## 3. Hallazgos por perfil

### 3.1 Satoshi Nakamoto

**Conocimiento publico util:**

- El whitepaper define Bitcoin como dinero P2P basado en prueba criptografica, sin intermediario y con seguridad basada en proof-of-work.
- La ventaja no es una tecnica de entrada/salida, sino una tesis de activo: escasez, resistencia a censura, liquidacion global y minimo riesgo de emisor.
- Los holdings atribuidos a Satoshi proceden de mineria temprana, no de trading activo.

**Aplicacion para bots:**

- Crear un **Fundamental Reserve Filter**:
  - liquidez diaria minima;
  - profundidad de orderbook;
  - antiguedad de red/protocolo;
  - riesgo de emisor/desbloqueos;
  - seguridad/capitalizacion;
  - narrativa estructural.
- Si el activo pasa el filtro, permitir estrategias de acumulacion o swing. Si no pasa, solo sandbox o nada.

**Conclusion:** Satoshi no aporta un setup de trading, aporta criterios de activo que reducen riesgo de universo.

### 3.2 Michael Saylor / Strategy

**Conocimiento publico util:**

- MicroStrategy adopto BTC como activo de reserva de tesoreria en 2020 con una tesis clara: proteger poder adquisitivo frente a depreciacion monetaria.
- Saylor no opera como trader de alta frecuencia; opera como acumulador de alta conviccion.
- La parte peligrosa es el uso de deuda/estructura corporativa. Eso no debe copiarse en bots minoristas.

**Aplicacion para bots:**

- Crear un **BTC Treasury Accumulator**:
  - compra periodica pequeña;
  - compra adicional solo en caidas controladas;
  - pausa si volatilidad realizada excede umbral;
  - no usar leverage;
  - reserva de cash para drawdowns;
  - salida parcial solo si tesis se invalida o exposicion supera limite.

**Regla sugerida:**

```text
Si BTC > SMA200 y volatilidad_30d < umbral:
  DCA normal
Si BTC cae 10-20% desde maximo local y funding no esta euforico:
  DCA extra pequeño
Si drawdown cartera > limite o vol > umbral:
  pausar compras, no vender en panico
```

**Conclusion:** util para un bot de acumulacion conservador, no para mejorar directamente el winrate de scalping.

### 3.3 Vitalik Buterin

**Conocimiento publico util:**

- Sus textos insisten en seguridad, descentralizacion real, limites de escalabilidad y tradeoffs tecnicos.
- Rechaza la idea de que todo se soluciona subiendo parametros; en blockchains, la robustez importa mas que la velocidad aparente.
- En DeFi, los riesgos relevantes son contrato, gobernanza, oraculos, liquidez, MEV y dependencia de infra centralizada.

**Aplicacion para bots:**

- Crear un **Protocol Quality Score** para decidir que activos/protocolos son operables:
  - TVL y volumen real;
  - antiguedad y auditorias;
  - historial de hacks;
  - concentracion de validadores/gobernanza;
  - dependencia de oraculos;
  - liquidez CEX/DEX;
  - unlocks/emisiones.
- Para Polymarket/DeFi, no basta con edge estadistico: hay que medir riesgo de venue/contrato.

**Conclusion:** Vitalik aporta filtros de calidad para evitar operar basura con buen grafico.

### 3.4 Changpeng Zhao / CZ

**Conocimiento publico util:**

- Su ventaja historica fue construir infraestructura: liquidez, distribucion, producto, fees, API y velocidad de listado.
- La leccion para bots no es una señal secreta, sino **microestructura**:
  - operar donde hay profundidad;
  - evitar spreads altos;
  - medir slippage real;
  - vigilar riesgo de exchange/API;
  - reducir costes.

**Aplicacion para bots:**

- Antes de activar cualquier bot, exigir:
  - spread medio inferior a umbral;
  - orderbook depth suficiente para el size;
  - fee model incluido en backtest;
  - slippage estimado por par y sesion;
  - fallback si API falla.

**Conclusion:** CZ no da una estrategia copiables; si queremos copiar algo, es obsesion por ejecucion y liquidez.

### 3.5 Cameron y Tyler Winklevoss

**Conocimiento publico util:**

- Tesis de BTC como activo de largo plazo y construccion de infraestructura regulada.
- Enfoque de custodia, cumplimiento y supervivencia institucional.

**Aplicacion para bots:**

- Para cualquier paso futuro a real:
  - separar wallet de trading de wallet de reserva;
  - limites por venue;
  - no concentrar todo en un exchange;
  - logs de decision y conciliacion;
  - retiro periodico de beneficios.

**Conclusion:** utiles para arquitectura de custodia y gestion de contraparte, no para setups intradia.

### 3.6 Ivan Scherman

**Conocimiento publico util:**

- Business Insider recoge que logro +491,4% en el World Cup Championship of Futures Trading 2023.
- La parte mas importante: no lo plantea como un trader discrecional, sino como gestor cuantitativo con cientos de modelos.
- Enfatiza:
  - evidencia estadistica;
  - pruebas en mercados alcistas, bajistas, laterales y con distinta volatilidad;
  - diversificacion real entre activos/modelos;
  - stops definidos por el comportamiento historico de cada tesis;
  - tratar cada trade como potencial perdida grande;
  - ganancias pequeñas repetidas en vez de depender de una apuesta.

**Aplicacion directa al proyecto actual:**

El stack ya tiene piezas alineadas:

- `scripts/walkforward_eval.py`
- `scripts/strategy_validation.py`
- `scripts/bot_orchestrator.py`
- filtros OOS, `profit_factor`, drawdown y `stability_score`
- bots por estilo: pullback, trend, grid, breakout, reversion, session sweep

Lo que falta para acercarnos al enfoque Scherman:

1. **Mas modelos pequeños, no un unico superbot.**
   - Cada bot debe ser una tesis aislada.
   - Cada tesis debe tener parametros y stop propios.

2. **Stops por tesis, no stop generico universal.**
   - Calcular MAE historico por setup.
   - Stop = percentil 75/85 del MAE de trades ganadores + buffer.
   - Si el trade supera el MAE tipico ganador, la tesis probablemente fallo.

3. **Asignacion de capital por performance robusta.**
   - No basta winrate.
   - Ranking recomendado:
     - OOS expectancy;
     - profit factor;
     - max drawdown;
     - stability score;
     - correlacion con otros bots;
     - degradacion reciente.

4. **Diversificacion cross-asset real.**
   - SOL, BNB, XRP estan correlacionados en risk-on/risk-off.
   - Anadir filtros por BTC/ETH dominance, funding, volatilidad y sesion.

**Conclusion:** Scherman es la fuente mas accionable para mejorar bots.

### 3.7 Bern Skorupinski

**Estado de la informacion:**

- Hay menciones en torno a competiciones de trading, pero no encontre suficiente material publico detallado y verificable sobre reglas concretas, stops, mercados y sizing.

**Aplicacion:**

- No usarlo como fuente de estrategia.
- Mantener solo la leccion generica de competicion: disciplina, gestion de riesgo y auditoria.

**Conclusion:** baja utilidad operativa hasta encontrar entrevistas o track records verificables.

### 3.8 Traders anonimos en rankings: Ray Yiu, Superprofeta, etc.

**Lo real:**

- Los leaderboards de exchanges pueden mostrar retornos enormes en futuros/perpetuos.
- Suelen explotar momentum, apalancamiento, rotacion rapida, eventos de volatilidad y a veces grid/martingala.

**Problema:**

- No sabemos capital inicial, riesgo de ruina, liquidaciones previas, cuentas cerradas, copytrading incentivado ni si el ranking selecciona supervivientes.
- Alto ROI sin max drawdown verificable no es una ventaja, es una foto incompleta.

**Aplicacion segura:**

- Usarlos como generador de hipotesis:
  - momentum breakout despues de compresion;
  - scalping en funding/volatilidad;
  - grid en rangos con kill switch;
  - mean reversion solo con volatilidad acotada.
- Prohibido promover una idea de leaderboard sin:
  - backtest con fees/slippage;
  - OOS;
  - walk-forward;
  - max consecutive losses;
  - simulacion de liquidacion;
  - cap de leverage.

**Conclusion:** fuente de ideas, no de confianza.

---

## 4. Estrategias nuevas o mejoras propuestas

### 4.1 Quant Strategy Incubator

**Prioridad:** muy alta  
**Objetivo:** copiar el enfoque Scherman: muchos modelos pequeños, evaluados con metodo cientifico.

**Diseno:**

- Cada estrategia se declara como JSON:
  - universo;
  - timeframe;
  - reglas de entrada;
  - reglas de salida;
  - stop por tesis;
  - take profit;
  - regimenes permitidos;
  - costes;
  - parametros.
- El incubador ejecuta:
  - backtest in-sample;
  - OOS;
  - walk-forward;
  - Monte Carlo de orden de trades;
  - sensibilidad de parametros;
  - penalizacion por complejidad.

**Gate minimo recomendado:**

```json
{
  "min_oos_trades": 30,
  "min_profit_factor": 1.20,
  "max_drawdown_pct": 6.0,
  "min_return_drawdown_ratio": 0.35,
  "min_stability_score": 60,
  "max_param_sensitivity_drop_pct": 35,
  "max_correlation_to_active_bots": 0.70
}
```

El config actual usa `min_oos_trades=12`, `min_profit_factor=1.1`, `max_drawdown_pct=8.0`. Para promocion real, lo subiria gradualmente; para paper exploratorio puede quedarse como esta.

### 4.2 Stop por MAE/MFE de tesis

**Prioridad:** alta  
**Motivo:** mejora PnL aunque el winrate no suba, porque corta antes los trades cuya tesis ya fallo.

**Implementacion:**

- Registrar por trade:
  - max adverse excursion (MAE);
  - max favorable excursion (MFE);
  - duracion;
  - regimen;
  - volatilidad al entrar;
  - spread/slippage.
- Por bot/setup:
  - calcular MAE de ganadores;
  - calcular MAE de perdedores;
  - stop recomendado = zona donde los ganadores raramente sobreviven.

**Ejemplo:**

Si el 80% de ganadores de `sol_pb` nunca cae mas de 0,65 ATR contra la entrada, un stop de 1,8 ATR puede estar regalando perdida. Probar stop dinamico 0,8-1,0 ATR en shadow.

### 4.3 Allocation Engine tipo portfolio manager

**Prioridad:** alta  
**Objetivo:** no solo RUN/PAUSE; asignar mas size a bots robustos y menos a bots debiles.

**Score sugerido:**

```text
capital_score =
  0.30 * oos_expectancy_z
  + 0.20 * profit_factor_z
  + 0.20 * stability_score
  - 0.15 * drawdown_penalty
  - 0.10 * correlation_penalty
  - 0.05 * recent_degradation
```

**Reglas:**

- Ningun bot > 35% del capital paper.
- Bots test_candidate empiezan con 5-10%.
- Si dos bots correlacionan > 0,70, cap conjunto.
- Si regime = risk_off, reducir todo salvo estrategias explicitamente validadas para risk_off.

### 4.4 Bot Saylor: acumulacion BTC/blue-chip con riesgo controlado

**Prioridad:** media  
**Uso:** no busca winrate de scalping; busca exposicion estructural con mejor timing.

**Reglas iniciales:**

- Universo: BTC, ETH opcional.
- Comprar solo spot/paper.
- DCA base semanal/diario pequeno.
- DCA extra si:
  - precio bajo SMA50 pero sobre SMA200, o
  - caida 10-20% sin ruptura estructural.
- Pausar si:
  - BTC bajo SMA200 y pendiente SMA200 negativa;
  - drawdown cartera > limite;
  - volatilidad realizada > percentil 80.

### 4.5 Bot de momentum post-compresion

**Prioridad:** media-alta  
**Origen:** competidores/leaderboards de derivados, pero con guardrails.

**Setup:**

- Detectar compresion: Bollinger Band Width o ATR percentil bajo.
- Confirmar breakout con volumen y cierre por encima de rango.
- Evitar entradas si funding extremadamente positivo.
- Stop por ATR/MAE.
- Salida parcial en 1R y trailing en 2R.

**Promocion:** solo si supera OOS y no esta altamente correlacionado con `box_breakout`.

### 4.6 Bot de rango/grid con kill switch real

**Prioridad:** alta para mejorar grids existentes  
**Problema:** los grids mueren cuando un rango se convierte en tendencia.

**Reglas:**

- Activar solo en regimen sideways confirmado.
- Desactivar si:
  - ADX sube sobre umbral;
  - ruptura de rango con volumen;
  - volatilidad supera percentil;
  - drawdown de inventario excede limite.
- Reducir inventario al romper rango, no promediar indefinidamente.

### 4.7 Filtro fundamental/onchain para universos

**Prioridad:** media  
**Origen:** Satoshi/Vitalik/Winklevoss.

**Inputs posibles:**

- liquidez CEX;
- volumen real;
- unlocks;
- funding;
- open interest;
- TVL;
- actividad onchain;
- menciones sociales normalizadas;
- riesgo de contrato/protocolo.

**Uso:** si el score fundamental es bajo, el bot solo puede operar en sandbox o con size minimo.

---

## 5. Cambios concretos recomendados para el repo

### Fase 1 - Rapida y de alto impacto

1. **Endurecer gates de promocion**
   - Mantener thresholds actuales para observacion paper.
   - Crear segundo nivel `promotion_gate` mas exigente:
     - `min_oos_trades >= 30`
     - `profit_factor >= 1.20`
     - `max_drawdown_pct <= 6`
     - `stability_score >= 60`

2. **Anadir MAE/MFE al modelo de trades**
   - Campos nuevos o tabla auxiliar:
     - `mae_pct`
     - `mfe_pct`
     - `mae_atr`
     - `mfe_atr`
     - `entry_regime`
     - `entry_volatility_pct`

3. **Generar informe por bot con stop recomendado**
   - Script: `scripts/mae_mfe_stop_report.py`
   - Output: `runtime/validation/stop_recommendations.json`

4. **Correlacion entre bots**
   - Medir correlacion de PnL diario/semanal por bot.
   - Penalizar bots que ganan/pierden al mismo tiempo.

### Fase 2 - Incubadora cuantitativa

1. Crear formato `strategies/*.json`.
2. Crear runner de backtest comun.
3. Registrar resultados en `runtime/strategy/incubator_report.json`.
4. Integrar con `scripts/bot_orchestrator.py` para que un bot nuevo no pueda RUN sin `promotion_gate=true`.

### Fase 3 - Asignacion dinamica

1. Pasar de `max_running_bots` a `capital_weight` por bot.
2. Implementar score de asignacion.
3. Rebalancear solo en paper y con cambios suaves:
   - max cambio por ciclo: 10-15%;
   - cooldown tras degradacion;
   - cap por estilo/regimen.

---

## 6. Reglas de oro para copiar estrategias sin copiar ruina

1. **No copiar ROI sin drawdown.**
   - ROI aislado no vale nada.

2. **No copiar leaderboards sin saber supervivencia.**
   - Las cuentas liquidadas no aparecen arriba.

3. **No optimizar winrate a costa de payoff.**
   - Winrate alto con perdidas grandes acaba mal.

4. **Separar edge de ejecucion.**
   - Una regla rentable en backtest puede morir por spread, slippage o latencia.

5. **Una estrategia = una tesis.**
   - Si mezcla tendencia, grid, reversion y martingala, no se puede auditar.

6. **El stop pertenece a la tesis.**
   - Stop universal por porcentaje fijo suele ser inferior a stop por MAE/ATR/regimen.

7. **El bot debe saber cuando no operar.**
   - La mayor mejora de PnL suele venir de filtrar malos contextos, no de mas entradas.

---

## 7. Backlog priorizado para Reacher

### P0

- Crear `promotion_gate` separado de `validation_gate`.
- Anadir MAE/MFE y reporte de stops por tesis.
- Penalizar correlacion entre bots en el orquestador.

### P1

- Crear `Quant Strategy Incubator` con estrategias declarativas.
- Crear allocation score por bot.
- Crear filtro de liquidez/spread/slippage antes de permitir RUN.

### P2

- Bot de acumulacion BTC/ETH tipo treasury.
- Bot momentum post-compresion en shadow.
- Fundamental/onchain score para universos.

### P3

- Scraper controlado de leaderboards solo para ideas, nunca para auto-copy.
- Evaluacion de copytrading paper si se puede auditar historico completo.

---

## 8. Fuentes consultadas

- Satoshi Nakamoto Institute: Bitcoin whitepaper.
- Vitalik Buterin: `The Limits to Blockchain Scalability` e `In Defense of Bitcoin Maximalism`.
- Business Insider: entrevista/resumen sobre Ivan Scherman y su +491,4% en World Cup Championship of Futures Trading 2023.
- Global Trader Rankings: perfil de Ivan Scherman y metodologia de rankings.
- World Cup Trading Championships: standings oficiales y disclaimer de riesgo.
- Strategy/MicroStrategy y fuentes publicas sobre la adopcion de BTC como tesoreria.
- Material publico de Gemini/Cryptopedia y Binance Academy sobre educacion cripto/riesgo.

---

## 9. Decision recomendada

No construir un bot que intente "ser Saylor" o "ser Scherman" de forma literal. Construir el sistema que permite que una estrategia sobreviva como sobreviviria en un entorno profesional:

- muchas tesis pequeñas;
- validacion dura;
- stops por datos;
- asignacion dinamica;
- control de correlacion;
- filtro de liquidez;
- apagar antes de que el drawdown mate la cuenta.

La mejora mas inmediata para winrate + PnL esperada esta en:

1. filtrar regimen/contexto antes de entrar;
2. ajustar stops por MAE/MFE;
3. endurecer promocion OOS;
4. asignar capital segun robustez y correlacion, no solo segun bot encendido/apagado.

