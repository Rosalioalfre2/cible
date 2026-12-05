# Pendientes Fase 4 (campaigns + importacion)

- Worker: ahora debe escuchar también la cola `campanas`: `procrastinate worker -q flujos -q campanas`. Las migraciones de Procrastinate solo existen en PostgreSQL (con `DATABASE_URL`).
- `procesar_secuencias_task` es periódica (cada minuto) y también lanza campañas `programada` vencidas.
- Sin PostgreSQL no se probó `select_for_update(skip_locked)` ni el encolado real; los tests usan `FLOWS_SYNC` (un lote en línea).
- Plantillas: en captura solo lee `Channel.configuracion["plantillas_simuladas"]`; la llamada live a Graph (`/{waba_id}/message_templates`) no se probó contra Meta. Crear plantillas en Meta desde el CRM no está hecho.
- Campaña con plantilla: se envían `template_name` e idioma, sin variables (`components`).
- CSAT: no existía en inbox; se añadió `CsatResponse`. Falta quien dispare la encuesta al resolver una conversación.
- Importación: formato de columnas supuesto (contactos: alias de `contacts`; embudos: `embudo,etapa,orden,tipo_cierre`; reglas: `tipo,nombre,contenido,estrategia,max_conversaciones`). Ajustar con una exportación real.
- Nuevo permiso `importacion:datos:importar` (solo Administrador); correr `seed_permisos`. Falta `bun run check:permisos` y regenerar `openapi/crm.json` + tipos (se dejó al coordinador).
- Migración `campaigns/0001_initial` creada; `importacion` no tiene modelos.
