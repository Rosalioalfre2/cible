## Qué cambia y por qué

<!-- Explica el problema y la solución en pocas líneas. Enlaza el issue si existe: "Cierra #123". -->

## Cómo probarlo

<!-- Pasos para ver el cambio funcionando. -->

## Lista de verificación

- [ ] `uv run python -m pytest` y `uv run ruff check .` pasan
- [ ] `bun run typecheck`, `bun run lint` y `bun run build` pasan
- [ ] Si cambié la API: regeneré `backend/openapi/crm.json` y los tipos del frontend
- [ ] Si agregué permisos: actualicé `permissions_catalog.py` y `bun run check:permisos` pasa
- [ ] Agregué o actualicé pruebas
- [ ] No incluí secretos ni datos de personas reales
