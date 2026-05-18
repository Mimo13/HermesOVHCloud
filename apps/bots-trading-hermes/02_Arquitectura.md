# 🚀 Proyecto: Shadow Copy-Trading Bot para Polymarket

**Basado en:** Video de OpenClaw — DeepSeek V4 Flash + Hermes Agent
**Carpeta:** `/Volumes/Almacen/Desarrollo/bots-trading-hermes/`
**Estado:** PLANIFICACIÓN

---

## 📋 Índice del Proyecto

| Archivo | Contenido |
|---------|-----------|
| `01_Analisis_Video_OpenClaw.md` | Análisis del video + diseño del dashboard reconstruido de las capturas |
| `02_Arquitectura.md` | **Este archivo** — Diseño del sistema, roadmap |
| `03_Comandos_Utiles.md` | Comandos Hermes Agent y Polymarket |

---

## 🏗️ Arquitectura del Sistema

### Visión General

```
┌──────────────────────────────────────────────────────────────────┐
│                     OUTCOMEIQ_SHADOW                             │
│                  POLYMARKET COPY ALPHA                           │
│                                                                  │
│  ┌─────────────────────────┐    ┌────────────────────────────┐   │
│  │    WEB DASHBOARD        │    │    HERMES AGENT            │   │
│  │    (localhost:8000)     │    │    (Backend lógico)        │   │
│  │                         │    │                            │   │
│  │  ┌───────────────────┐  │    │  ┌──────────────────────┐ │   │
│  │  │ Shadow Copy       │  │◄───►  │ Discovery Agent     │ │   │
│  │  │ Control Panel     │  │    │  │ (analiza al trader) │ │   │
│  │  └───────────────────┘  │    │  └──────────────────────┘ │   │
│  │  ┌───────────────────┐  │    │                            │   │
│  │  │ Wallet / Equity   │  │    │  ┌──────────────────────┐ │   │
│  │  │ P&L / Strategy    │  │    │  │ Signal Generator    │ │   │
│  │  └───────────────────┘  │    │  │ (monitoreo + copia) │ │   │
│  │  ┌───────────────────┐  │    │  └──────────────────────┘ │   │
│  │  │ DECISION LOG      │  │◄───►                            │   │
│  │  │ Live (razonamien- │  │    │  ┌──────────────────────┐ │   │
│  │  │ to de la IA)      │  │    │  │ Risk Manager        │ │   │
│  │  └───────────────────┘  │    │  │ (filtros, límites)  │ │   │
│  │  ┌───────────────────┐  │    │  └──────────────────────┘ │   │
│  │  │ Open Positions    │  │    │                            │   │
│  │  │ Orders - Recent   │  │    │  ┌──────────────────────┐ │   │
│  │  └───────────────────┘  │    │  │ Executor Agent      │ │   │
│  │  ┌───────────────────┐  │    │  │ (Paper / Real)      │ │   │
│  │  │ Agent Status      │  │    │  └──────────────────────┘ │   │
│  │  │ (WATCH→CHECK→     │  │    │                            │   │
│  │  │  SIMULATE→LOG)    │  │    │  Skills: polymarket,      │   │
│  │  └───────────────────┘  │    │  terminal, cron            │   │
│  └─────────────────────────┘    └────────────────────────────┘   │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │               POLYMARKET API                                │ │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐                  │ │
│  │  │Gamma API │  │ CLOB API │  │Data API  │                  │ │
│  │  │mercados  │  │precios   │  │trades    │                  │ │
│  │  └──────────┘  └──────────┘  └──────────┘                  │ │
│  └─────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────┘
```

### Componentes

#### 1. Web Dashboard (Frontend)
**Rol:** Interfaz visual de control y monitoreo
**Tecnología sugerida:** Streamlit (Python) — por su facilidad para crear dashboards en localhost
**Puerto:** 8000

**Paneles:**
- **Shadow Copy Control** — Configuración del trader a copiar y sizing
- **Wallet / Equity** — Estado financiero de la cuenta paper
- **P&L / Shadow** — Estadísticas de operaciones copiadas/saltadas
- **Strategy** — Filtros (MAX ENTRY, MIN SIZE, KILL SWITCH)
- **Decision Log** — Tabla live con TIME, MARKET, SIDE, PX, ACTION, WHY
- **Target Feed** — Última operación del trader seguido
- **Open Positions** — Posiciones activas actuales
- **Orders - Recent** — Órdenes recientes
- **Agent Status** — WATCH → CHECK → SIMULATE → LOG

#### 2. Discovery Agent (Análisis del Trader)
- **Input:** URL/@ del perfil de Polymarket del trader
- **Output:** Perfil completo (estrategia, win rate, mercados favoritos)
- **Cómo:** Consulta trades históricos vía Data API de Polymarket
- **Datos a extraer:** dirección wallet, mercados frecuentes, tamaño promedio de apuesta, side preferido (BUY/SELL)

#### 3. Signal Generator (Generador de Señales)
- **Input:** Nueva actividad del trader objetivo
- **Output:** Señal de copy-trade (qué mercado, qué side, qué precio, qué tamaño)
- **Mecanismo:** Monitoreo periódico (cada N minutos o tiempo real vía polling)
- **Reglas de filtrado (inspiradas del dashboard):**
  - `approved trader` — trader en lista blanca
  - `allowed market type` — tipo de mercado permitido
  - `leader size above threshold` — tamaño de apuesta del líder >= MIN SIZE (ej: $25)
  - `price below max` — precio <= MAX ENTRY (ej: $0.95)

#### 4. Risk Manager (Gestión de Riesgo)
- **Input:** Señal de trade + estado actual
- **Output:** Señal filtrada o aprobada
- **Parámetros:**
  - `bet $X.XX` — monto por apuesta
  - `max exposure $X.XX` — exposición máxima total
  - `KILL SWITCH` — parada de emergencia
  - `OVEREXPOSED` — alerta cuando se supera el límite

#### 5. Decision Logger
- **Input:** Señales (aprobadas y rechazadas)
- **Output:** Log estructurado (pantalla + archivo CSV/MD)
- **Formato:** `[timestamp] | market_id | side | size | px | action (COPY/SKIP) | why (razonamiento IA)`

#### 6. Executor Agent
- **Input:** Señal aprobada por Risk Manager
- **Output:** Orden ejecutada en Polymarket (paper o real)
- **Fase 1:** Paper trading (simulación sin fondos reales)
- **Fase 2:** Trading real (requiere wallet EIP-712)

---

## 🔌 APIs de Polymarket

| API | Endpoint | Uso |
|-----|----------|-----|
| **Gamma API** | `gamma-api.polymarket.com` | Buscar mercados, eventos |
| **CLOB API** | `clob.polymarket.com` | Precios en tiempo real, orderbook |
| **Data API** | `data-api.polymarket.com` | Trades históricos de un trader |

### Para el Copy Trading necesitamos:
1. ✅ **Leer trades de un trader** → Data API `/trades?maker=ADDRESS`
2. ✅ **Leer precios** → CLOB API `/price`, `/midpoint`
3. ✅ **Ver orderbook** → CLOB API `/book`
4. ❌ **Ejecutar órdenes** → Requiere wallet (MetaMask, privkey, EIP-712)

---

## 📊 Flujo Detallado de Operación

### Ciclo Principal (WATCH → CHECK → SIMULATE → LOG)

```
Ciclo se repite cada N minutos (configurable):

[WATCH]
  ├── Consultar trades recientes del trader objetivo
  ├── Comparar con últimos trades ya procesados
  └── Si hay trades NUEVOS → pasar a CHECK

[CHECK]
  ├── ¿Trader aprobado? (approved trader) → sí
  ├── ¿Tipo de mercado permitido? (allowed market type) → sí
  ├── ¿Tamaño del líder >= MIN SIZE ($25)? → sí
  ├── ¿Precio <= MAX ENTRY ($0.95)? → sí
  ├── ¿Exposición actual + nueva <= max exposure? → sí
  └── Si todo OK → pasar a SIMULATE

[SIMULATE]
  ├── Ejecutar paper trade (simulación)
  ├── Actualizar wallet/equity virtual
  └── Registrar posición abierta

[LOG]
  ├── Time: timestamp
  ├── Market: ID del mercado
  ├── Side: BUY/SELL
  ├── PX: precio de ejecución
  ├── ACTION: COPY (si pasó todo) / SKIP (si algún filtro falló)
  └── WHY: "approved trader, allowed market type, leader size above threshold, price below max"
```

---

## 🛠️ Tecnologías Propuestas

| Componente | Tecnología | Razón |
|-----------|-----------|-------|
| **Dashboard** | Streamlit (Python) | Rápido de prototipar, ideal para localhost |
| **Orquestador** | Hermes Agent | Ya configurado con DeepSeek V4 Flash |
| **Modelo IA** | DeepSeek V4 Flash | Gratis vía Nous Portal |
| **Datos mercado** | Polymarket API | Read-only, sin auth |
| **Monitoreo** | Cron jobs de Hermes | Periódico, configurable |
| **Logs** | CSV + Streamlit | Persistencia + visualización |
| **Almacenamiento** | Sistema de archivos local | Carpeta del proyecto |

---

## 🗺️ Roadmap

### Fase 0 — Setup y Trader Target [AHORA]
- [ ] Elegir el trader específico a copiar
- [ ] Decidir paper trading vs real
- [ ] Tener el perfil del trader analizado

### Fase 1 — Discovery + API [Semana 1]
- [ ] Consultar trades de un trader específico vía Data API
- [ ] Crear script de análisis de perfil del trader
- [ ] Determinar mercados favoritos, win rate, tamaño promedio

### Fase 2 — Dashboard + Decisiones [Semana 2]
- [ ] Construir el dashboard Streamlit con todos los paneles
- [ ] Implementar el Decision Log con razonamiento estructurado
- [ ] Implementar filtros (MAX ENTRY, MIN SIZE, KILL SWITCH)
- [ ] Conectar el dashboard con datos reales de la API

### Fase 3 — Monitoreo + Señales [Semana 3]
- [ ] Script de monitoreo periódico (cron cada 5 min)
- [ ] Generación de señales WATCH → CHECK → SIMULATE → LOG
- [ ] Risk Manager (exposición máxima, overexposed)
- [ ] Log de decisiones persistente en CSV

### Fase 4 — Paper Trading [Semana 4]
- [ ] Simulador de wallet (PAPER CASH, OPEN VALUE, TOTAL EQUITY)
- [ ] Ejecución simulada de órdenes
- [ ] Dashboard de rendimiento (COPIED, SKIPPED, P&L)

### Fase 5 — Trading Real (Opcional) [Futuro]
- [ ] Configurar wallet de Polymarket con fondos reales
- [ ] Implementar autenticación EIP-712
- [ ] Ejecución real con límites conservadores
