# Integración de Recomendaciones YouTube (2026-05-17)

## Vídeos analizados
1. https://youtu.be/JSYqHk9WMkY
- "Cómo crear una Estrategia de Trading Rentable (Tutorial Definitivo)" (Hobbiecode, 24:19)

2. https://youtu.be/HXjXgDFHpPg
- "Probé una IA que Crea Bots de Trading sin Programar" (Geek Review, 6:38)

---

## Resumen ejecutivo

- El vídeo 1 aporta metodología robusta para evitar overfitting (in-sample/out-of-sample + robustez).
- El vídeo 2 aporta enfoque de productividad (flujo no-code + copilot IA), pero menos rigor cuantitativo.
- Combinación recomendada: usar el proceso estadístico del vídeo 1 como gatekeeper obligatorio para cualquier bot nuevo, incluidos los que nazcan de herramientas IA/no-code como en vídeo 2.

---

## Recomendaciones guardadas (previas)

1. Pipeline anti-overfitting obligatorio por bot:
- train (in-sample), validate (out-of-sample), forward.
- no promover bots por backtest total si no pasan OOS.

2. Filtros mínimos para ranking/promoción:
- profit_factor >= umbral
- max_drawdown_pct <= umbral
- trades_count >= umbral
- return_drawdown_ratio >= umbral

3. Riesgo dinámico por volatilidad:
- SL/TP basados en ATR.
- riesgo por trade capado (1% recomendado, 3% máximo).

4. Walk-forward sencillo en runtime:
- ventanas rodantes
- stability_score por bot

5. Promoción/pausa automáticas:
- RUN solo si pasa OOS + walk-forward.
- pausa automática si estabilidad cae bajo umbral X ciclos.

---

## Qué añade el vídeo 2 al plan

### A. Capa de bootstrap de estrategias (rápida)
- Permitir que ideas de bots nazcan con asistencia IA/no-code para acelerar ideación.
- Importante: toda idea pasa por pipeline de validación interno antes de tocar producción.

### B. Estándar de evaluación para bots generados por IA
Todo bot nuevo debe traer:
- estrategia en formato declarativo (reglas entrada/salida/riesgo)
- parámetros explícitos (sin cajas negras no auditables)
- reporte de validación OOS y walk-forward
- costos simulados (fee + slippage)

### C. Política sobre claims de aprendizaje adaptativo / RL
- No activar adaptación online directa en producción al inicio.
- Fase 1: shadow mode (solo señales, sin ejecutar).
- Fase 2: paper con guardrails estrictos.
- Fase 3: promoción gradual solo si supera baseline estático.

---

## Plan conjunto (hacer los dos a la vez)

### Fase 1 (rápida, alto impacto)
1. Orquestador:
- añadir gates OOS + filtros estadísticos.
- bloquear auto-RUN sin validation_pass=true.

2. Runtime:
- script scripts/walkforward_eval.py que genere runtime/validation/<bot>.json.

3. Collector/API:
- exponer métricas de validación por bot (stability_score, oos_profit_factor, oos_drawdown).

### Fase 2 (experimental IA/no-code)
1. Definir formato de estrategia declarativa JSON.
2. Añadir importador de estrategias copilot-generated.
3. Ejecutar en sandbox/shadow con comparación contra baseline (KevinDaveyBot/FabianSpotLong).

---

## Decisión recomendada

Implementar primero Fase 1 completa.
Luego abrir Fase 2 solo para pruebas en sandbox.
Motivo: el vídeo 1 mejora fiabilidad real del sistema; el vídeo 2 acelera creación, pero sin gates duros aumenta riesgo de sobreajuste o bots opacos.

