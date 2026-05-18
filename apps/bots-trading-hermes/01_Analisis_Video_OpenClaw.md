# Análisis del Video — Copy Trading Bot en Polymarket (OpenClaw)

**Video:** https://www.youtube.com/watch?v=BAbBjFwEhxQ
**Creador:** OpenClaw (canal de IA en español) / Vera Badías
**Fecha del video:** ~Mayo 2026
**Duración:** 15:34

---

## Resumen del Video

El video es principalmente sobre **DeepSeek V4 Flash** funcionando **gratis dentro de Hermes Agent** a través de **Nous Portal**. El creador muestra:

1. Cómo instalar/configurar Hermes Agent con DeepSeek V4 Flash gratis
2. Pruebas de capacidad del modelo (generación de código HTML, videojuegos, etc.)
3. **El proyecto estrella: un Shadow Trading Bot para Polymarket** construido con Hermes Agent
4. También se muestra **Abacus.ai ChatLLM** como plataforma complementaria (con modelo etiquetado como "GPT-5.5")

---

## El Dashboard: "OUTCOMEIQ_SHADOW POLYMARKET COPY ALPHA"

### Información Visual (confirmada por capturas del video)

La aplicación corre **localmente** en `http://127.0.0.1:8000`. Es una app web Python (probablemente Streamlit o Flask) con **tema oscuro y estética terminal** (texto verde/amarillo/naranja sobre fondo negro).

### Layout del Dashboard

```
┌─────────────────────────────────────────────────────────────┐
│  OUTCOMEIQ_SHADOW POLYMARKET COPY ALPHA                      │
│  [AGENT STOPPED] [PAPER ONLY] [PHASE IDLE]     10:58:54 PM  │
├──────────┬──────────────────────────────────┬────────────────┤
│ WALLET   │ SHADOW COPY CONTROL              │ AGENT STATUS   │
│          │                                   │                │
│ MODE:    │ Copy Source: [ @surfandturf  ]   │ What is the    │
│ SHADOW   │ [SET SOURCE] [BONEREAPER]        │ Agent Doing?   │
│          │                                   │ 1. WATCH       │
│ Paper:   │ bet [$20.00]  max [$20.00]       │ 2. CHECK       │
│ $0       │ [SET SIZE]  [RUN] [STOP] [TEST]  │ 3. SIMULATE    │
│          │                                   │ 4. LOG         │
│ Open Val:│ ───────────────────────────────── │                │
│ $10,970  │ DECISION LOG - LIVE              │ OPEN POSITIONS │
│          │ TIME│MARKET│SIDE│PX│ACTION│WHY   │ Ducks          │
│ Equity:  │ ... │ ...  │BUY │.51│ COPY │...  │ Up             │
│ $1,000   │ ... │ ...  │BUY │.52│ COPY │...  │ Golden Knights │
│          │                                   │ ...            │
│ COPIED:  │ LIVE MARKET / TARGET FEED         │                │
│ 1846     │ Iran closes its airspace by       │ ORDERS - RECENT│
│ SKIPPED: │ May 18? → BUY @ 0.890            │ TIME│MK...     │
│ 428      │                                   │ ...│...│open   │
│          │                                   │                │
│ STRATEGY │                                   │                │
│ MAX ENTRY│                                   │                │
│  <= $0.95│                                   │                │
│ MIN SIZE │                                   │                │
│ >= $25.00│                                   │                │
│ KILL     │                                   │                │
│ SWITCH ON│                                   │                │
├──────────┴──────────────────────────────────┴────────────────┤
│  [Cámara del presentador en PIP]  [Controles YouTube]        │
└─────────────────────────────────────────────────────────────┘
```

### Paneles en Detalle

#### 1. Barra Superior (Estado del Sistema)
- **Nombre:** `OUTCOMEIQ_SHADOW POLYMARKET COPY ALPHA`
- **Estado del agente:** `AGENT STOPPED` (rojo), `AGENT RUNNING` (verde)
- **Modo:** `PAPER ONLY` (simulación) — en verde
- **Fase:** `PHASE IDLE` o `PHASE RUNNING`
- **Reloj:** hora actual

#### 2. Shadow Copy Control (Panel de Configuración)
- **Copy Source:** Campo de texto para pegar la URL del perfil de Polymarket a copiar (ej: `@surfandturf`, `@bonereaper`)
- **Botones:**
  - `SET SOURCE` — confirma la fuente
  - `BONEREAPER` — atajo a perfil predefinido
  - `RUN SHADOW COPY` (amarillo) — inicia el bot
  - `STOP` — detiene el bot
  - `TEST ONCE` — ejecuta una iteración de prueba
- **Sizing:**
  - `bet $X.XX` — monto por cada apuesta individual
  - `max exposure $X.XX` — límite máximo de exposición
  - `SET SIZE` — confirma los valores

#### 3. Wallet / Equity (Columna Izquierda)
- **MODE:** SHADOW
- **TARGET:** dirección del trader seguido
- **PAPER CASH:** $0.00
- **OPEN VALUE:** $10,970.00 (valor de posiciones abiertas)
- **TOTAL EQUITY:** $1,000.00

#### 4. P&L / Shadow (Estadísticas)
- **REALIZED:** $0.00
- **COPIED:** 1846 operaciones
- **SKIPPED:** 428 operaciones
- **OVEREXPOSED:** $9,970.00 (en rojo)

#### 5. Strategy (Filtros de Estrategia)
- **MAX ENTRY:** <= $0.95 (precio máximo de compra)
- **MIN SIZE:** >= $25.00 (tamaño mínimo de la apuesta del líder para copiar)
- **KILL SWITCH:** ON (interruptor de parada de emergencia)

#### 6. LIVE MARKET / TARGET FEED (Panel Central Superior)
- Muestra la última operación del trader seguido en tiempo real
- Ejemplo: "Iran closes its airspace by May 18?" → Outcome: No, Side: BUY, PX: 0.890, Size: 50.00

#### 7. DECISION LOG — LIVE (¡El Corazón del Sistema!)
Tabla en tiempo real con columnas:
| TIME | MARKET | SIDE | PX | ACTION | WHY |
|------|--------|------|----|--------|-----|
| 2:00:17 | ID_mercado | BUY | 0.510 | COPY | approved trader, allowed market type, leader size above threshold, price below max |

- **ACTION:** COPY (verde) o SKIP (rojo)
- **WHY:** Razonamiento estructurado del agente IA explicando cada decisión

#### 8. What is the Agent Doing? (Columna Derecha)
Lista de pasos lógicos del agente:
1. **WATCH** — Observa actividad del trader
2. **CHECK** — Verifica precio, tamaño, reglas
3. **SIMULATE** — Simula el paper copy
4. **LOG** — Registra la decisión

#### 9. Open Positions / Orders - Recent
- **Open Positions:** Lista de mercados donde el bot tiene apuestas activas (Ducks, Up, Golden Knights, etc.)
- **Orders - Recent:** Tabla de órdenes recientes con TIME, MARKET, SIDE, SIZE, PX, STATUS

---

## Flujo de Operación (completo)

```
1. Pegar enlace del trader en Polymarket → "SET SOURCE"
2. Configurar Sizing (bet $, max exposure)
3. Presionar "RUN SHADOW COPY"
4. El agente entra en ciclo:
   a. WATCH: Observa actividad del trader objetivo
   b. CHECK: Verifica precio ≤ MAX ENTRY, tamaño del líder ≥ MIN SIZE
   c. SIMULATE: Simula la copia en paper trading
   d. LOG: Registra la decisión con razonamiento
5. Cada decisión queda visible en el DECISION LOG
6. Las posiciones abiertas se muestran en OPEN POSITIONS
7. KILL SWITCH para detener todo de emergencia
```

### Criterios de Decisión del Agente
El "WHY" en el log revela las reglas que usa el agente:
1. **approved trader** — el trader está en la lista de permitidos
2. **allowed market type** — el tipo de mercado está permitido
3. **leader size above threshold** — la apuesta del líder supera el mínimo configurado
4. **price below max** — el precio está por debajo del MAX ENTRY

---

## Estado del Proyecto (según el video)
- **Completado:** Dashboard, análisis del trader, generación de señales, decision log, paper trading
- **Incompleto:** Faltaba conectar el agente que ejecuta las órdenes reales
- El creador ofreció el repo en GitHub a miembros de su comunidad ("La Cofradía")

---

## Lo que Sabemos vs Lo que No Sabemos

### Conocemos:
- ✅ El diseño completo del dashboard y sus paneles
- ✅ Que usa filtros: MAX ENTRY (<=$0.95) y MIN SIZE (>=$25)
- ✅ Que tiene un decision log con razonamiento de IA explicado
- ✅ Que tiene modo PAPER y sistema de KILL SWITCH
- ✅ El flujo WATCH → CHECK → SIMULATE → LOG
- ✅ Los traders que usa de ejemplo: @surfandturf y @bonereaper
- ✅ La app corre en localhost:8000 (Python/Streamlit probablemente)
- ✅ Que la IA explica cada decisión con texto estructurado

### No conocemos (habrá que desarrollarlo):
- ❌ El código fuente exacto (es privado de la comunidad)
- ❌ Cómo se conecta exactamente Hermes Agent con el dashboard web
- ❌ La implementación del motor de "WHY" (quién genera el razonamiento)
- ❌ La integración con la wallet de Polymarket para órdenes reales
- ❌ Si usa WebSockets o polling para monitorear al trader en tiempo real
