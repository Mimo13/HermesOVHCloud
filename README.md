# Hermes OVH Cloud Migration

Entorno de despliegue para migrar a OVH Cloud:
- bots-trading-hermes (API): puerto 8001
- bots-trading-autonomos (Dashboard FastAPI): puerto 8787
- PostgreSQL 16: puerto 5432
- Hermes Agent (opcional en contenedor; recomendado en host con systemd)

## Estructura

- `apps/bots-trading-hermes/`
- `apps/bots-trading-autonomos/`
- `services/postgres/init.sql`
- `docker-compose.yml`
- `.env.example`
- `scripts/backup_hermes_local.sh`
- `scripts/restore_hermes_vps.sh`

## Arranque local estilo VPS

1) Copia variables:

cp .env.example .env

2) Levanta stack:

docker compose up -d --build

3) Verifica:

docker compose ps
curl http://127.0.0.1:8001/api/status
curl http://127.0.0.1:8787/api/health

## Migración de estado Hermes Agent (host recomendado)

En máquina origen:

./scripts/backup_hermes_local.sh

En VPS:

- Instalar Hermes Agent
- Copiar ZIP de backup
- ./scripts/restore_hermes_vps.sh /ruta/al/hermes-backup-XXXX.zip
- hermes gateway install && hermes gateway start

## Notas

- El repo ignora runtime, históricos y secretos (.env, logs, runs, data mutable).
- Los datos persistentes van por volúmenes Docker (postgres_data, hermes_bot_data, dashboard_runtime, dashboard_data).
