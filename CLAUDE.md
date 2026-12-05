# CLAUDE.md

Guía técnica para trabajar en **Cible**, un CRM omnicanal de código abierto (AGPL-3.0). Las reglas para personas están en `CONTRIBUTING.md`.

## Arquitectura (4 contenedores, 100% PostgreSQL — sin Redis ni S3)

- **`postgres`** — PostgreSQL 16 + `pgvector`: datos del CRM, colas asíncronas (`procrastinate`), tiempo real SSE (`LISTEN/NOTIFY`), caché (`DatabaseCache`) y embeddings RAG.
- **`evolution`** — Evolution API v2 (WhatsApp Business QR) con `CACHE_REDIS_ENABLED=false` y `CACHE_LOCAL_ENABLED=true`, persistiendo en PostgreSQL.
- **`backend/`** — Django 6.1.4 + DRF 3.18 + `drf-spectacular` + `procrastinate` + `uvicorn` (ASGI). Python 3.14 + `uv`. Archivos multimedia en volumen local `/app/media`.
- **`frontend/`** — Next.js 16.5 + React 19.3 + TypeScript + `bun` + MUI 9.6 + Tailwind CSS 4.3 + `openapi-fetch` + TanStack Query + Zustand.

## Reglas obligatorias del proyecto

1. **Enfoque exclusivo:** Comunicación omnicanal, gestión de redes sociales (WhatsApp Oficial + QR, Instagram, Facebook, Chat Web) y flujos de comunicación con IA configurable. No mezclar lógica de pagos/facturación/ERP.
2. **Cero datos hardcodeados:** Catálogos, estados, permisos, canales y proveedores de IA viven en PostgreSQL y se consumen desde la API.
3. **Formato de fechas:** Mostrar siempre `dd/mm/yyyy` y `dd/mm/yyyy HH:mm` en toda la UI, pickers y exports (`frontend/src/utils/format.ts`). Las APIs intercambian ISO 8601.
4. **Loading states y errores:** Toda consulta muestra `Skeleton` o indicador de carga. Todos los errores pasan por `utils/apiError.ts` y `utils/notify.ts` (mensajes claros en español).
5. **Contratos sincronizados (OpenAPI + Permisos):**
   - Después de cambiar endpoints/serializers en Django: regenerar `backend/openapi/crm.json` (`python manage.py spectacular --file openapi/crm.json`) y ejecutar `bun run tipos:crm` en `frontend/`.
   - Permisos con formato `modulo:entidad:accion`, sembrados con `python manage.py seed_permisos` y verificados con `bun run check:permisos`.
6. **Modo seguro de envíos:** En desarrollo/staging `OUTBOUND_MODE=captura` evita envíos reales externos.
7. **Git:** Nunca hacer `git push` automáticamente y nunca añadir líneas `Co-Authored-By` ni atribución de herramientas en commits.

## Comandos principales

```bash
# Levantar stack completo en desarrollo (aplica docker-compose.override.yml automáticamente)
cp .env.example .env
docker compose up --build

# Backend local (uv)
cd backend && uv run python -m pytest
cd backend && uv run python manage.py spectacular --color --file openapi/crm.json

# Frontend local (bun)
cd frontend && bun run tipos:crm
cd frontend && bun run check:permisos
cd frontend && bun run typecheck
cd frontend && bun run lint
cd frontend && bun run build
```
