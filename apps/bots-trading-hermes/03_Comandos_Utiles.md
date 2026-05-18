# Comandos Útiles — OUTCOMEIQ SHADOW v2

**Carpeta del proyecto:** `/Volumes/Almacen/Desarrollo/bots-trading-hermes/`
**Python:** `/opt/homebrew/bin/python3.11`

---

## Ejecución

```bash
# Iniciar dashboard
cd /Volumes/Almacen/Desarrollo/bots-trading-hermes
/opt/homebrew/bin/python3.11 -m streamlit run dashboard.py --server.port 8000

# Ejecutar un ciclo manual
/opt/homebrew/bin/python3.11 run.py --mode cycle

# Ver info del proyecto y traders
/opt/homebrew/bin/python3.11 run.py --mode info
```

---

## Traders Activos (5)

| Label | Wallet (abrev) | Avg $ | Dirección |
|-------|---------------|-------|-----------|
| Consistent Bull (BTC $5) | 0x8692a1a8...dfbac | $5.12 | BUY_UP |
| $20 Precision Trader | 0xe0229e10...d6603 | $20.00 | BUY_UP |
| Perfect $5 Striker | 0xc8d27d19...ca0e2 | $5.00 | BUY_UP |
| Multi-Asset Bull | 0x510ae1a6...77f | $5.67 | BUY_UP |
| Consistent Bear (Down) | 0xa42a794c...b8e | $5.71 | BUY_DOWN |

---

## Estrategia

| Parámetro | Valor |
|-----------|-------|
| MAX ENTRY PRICE | ≤ $0.95 |
| MIN LEADER SIZE | ≥ $5.00 |
| DEFAULT BET SIZE | $10.00 |
| MAX EXPOSURE TOTAL | $100.00 |
| INITIAL BALANCE | $200.00 (paper) |

---

## Archivos del proyecto

| Ruta | Descripción |
|------|-------------|
| `config.json` | Configuración (traders, estrategia) |
| `shadow_engine.py` | Motor v2 — multi-trader + resolución |
| `polymarket_api.py` | Wrapper API Polymarket |
| `paper_wallet.py` | Wallet paper trading |
| `dashboard.py` | Streamlit dashboard (auto-refresh cada 20s) |
| `run.py` | Entry point |
| `data/decision_log.csv` | Log de decisiones |
| `data/wallet.json` | Estado del wallet |
| `data/engine_state.json` | Estado del motor |
| `capturas-video/` | Capturas de referencia |
