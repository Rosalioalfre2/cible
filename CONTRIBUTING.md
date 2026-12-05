# Cómo contribuir a Cible

Gracias por querer ayudar. Esta guía explica cómo proponer cambios, aunque nunca hayas colaborado en un proyecto de código abierto.

## Formas de ayudar

- **Reportar un error**: abre un *issue* con la plantilla "Reporte de error".
- **Proponer una mejora**: abre un *issue* con la plantilla "Propuesta de mejora" antes de escribir mucho código.
- **Corregir o escribir código, documentación o traducciones**: envía un *pull request* (PR).
- **Probar con cuentas reales** (correo, Telegram, Meta): cuéntanos qué funcionó y qué no.

Los issues con la etiqueta `good first issue` son una buena forma de empezar.

Las vulnerabilidades **no se reportan en un issue público**: sigue [SECURITY.md](SECURITY.md).

## Cómo enviar un pull request

1. Haz un *fork* del repositorio y clónalo.
2. Crea una rama con un nombre descriptivo: `git switch -c arregla-filtro-canales`.
3. Haz tus cambios en commits pequeños y con mensajes claros, en español o en inglés.
4. Ejecuta las verificaciones (abajo) y corrige lo que falle.
5. Sube la rama a tu fork y abre el PR contra `main`. Rellena la plantilla.
6. Un mantenedor lo revisará. Puede pedirte cambios: es normal. Cuando el CI pasa y hay aprobación, se integra con *squash and merge*.

Un PR pequeño y enfocado se revisa más rápido que uno grande. Si el cambio es grande, abre antes un issue para acordar el enfoque.

## Preparar el entorno

Necesitas Docker con Compose v2, `uv` (Python 3.13 o superior) y `bun`.

```bash
./scripts/generar-env.sh
docker compose up --build        # stack completo con datos de demostración
```

## Verificaciones antes de abrir el PR

```bash
# Backend
cd backend
uv run python -m pytest
uv run ruff check .
uv run python manage.py makemigrations --check --dry-run

# Frontend
cd frontend
bun run typecheck
bun run lint
bun run check:permisos
bun run build
```

El CI ejecuta lo mismo en cada PR.

## Reglas del proyecto

1. **Sin datos fijos en el código.** Catálogos, estados, permisos, canales y proveedores de IA viven en la base de datos y se consumen desde la API.
2. **Permisos** con formato `modulo:entidad:accion`. Se declaran en `backend/apps/core/permissions_catalog.py`, se siembran con `seed_permisos` y se verifican con `bun run check:permisos`.
3. **Contrato OpenAPI sincronizado.** Si cambias endpoints o serializers, regenera `backend/openapi/crm.json` (`uv run python manage.py spectacular --file openapi/crm.json`) y los tipos del frontend (`bun run tipos:crm`), y súbelos en el mismo PR.
4. **Fechas** siempre `dd/mm/yyyy` y `dd/mm/yyyy HH:mm` en la interfaz (usa `frontend/src/utils/format.ts`). Las APIs usan ISO 8601.
5. **Cargas y errores**: toda consulta muestra un `Skeleton` o indicador de carga, y los errores pasan por `utils/apiError.ts` y `utils/notify.ts` con mensajes claros en español.
6. **Envíos seguros.** Nunca envíes mensajes reales desde pruebas: usa `OUTBOUND_MODE=captura` o simulaciones.
7. **Pruebas.** Todo cambio de comportamiento lleva su prueba. Los webhooks deben verificar firma o secreto.
8. **Secretos.** Nunca subas claves, tokens, `.env` ni datos de personas reales.
9. **Migraciones**: una por cambio de modelo, y deben poder aplicarse sobre datos existentes.

## Licencia de tus contribuciones

Al enviar un PR aceptas que tu aporte se publique bajo la licencia del proyecto, [AGPL-3.0](LICENSE).

## Conducta

Participar implica respetar el [Código de Conducta](CODE_OF_CONDUCT.md).
