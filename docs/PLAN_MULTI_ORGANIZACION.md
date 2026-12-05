# Plan: Cible multi-organización con administración de plataforma

Estado: borrador para ejecutar en pareja (Claude + Gemini). Nada de esto está implementado.

## 1. Objetivo

Un solo despliegue (una base de datos, un backend, un frontend) que sirva a varias organizaciones totalmente aisladas, y un rol de **administrador de plataforma** que cree, suspenda y supervise organizaciones desde la propia interfaz.

## 2. Punto de partida (verificado en el código)

Ya aísla:
- 9 modelos con FK `organizacion`; los `unique_together` son por organización.
- `OrgScopedViewSet` (`apps/ai_engine/views.py`) filtra por `request.user.organizacion_id` y asigna la organización al crear.
- Los webhooks resuelven el canal por `Channel.webhook_public_token` (único) y de ahí la organización.
- Test existente: `test_rbac_and_tenant_isolation_crm`.

Huecos que este plan cierra:
1. `PublicBrandingView` (`apps/core/views.py`) devuelve la primera organización activa: el login siempre muestra la marca de la primera.
2. `OrganizationConfigView._get_org` crea una `Organization` vacía si el usuario no tiene ninguna.
3. `seed_admin` / `seed_demo` asumen una sola organización.
4. `User.is_superuser` hoy significa "todos los permisos dentro de su organización" (`get_permisos_codigos`, `has_perm_code`). No distingue al administrador de plataforma. `User.organizacion` es nullable.
5. No hay forma de crear una organización con su rol Administrador y su primer usuario.
6. Cada ViewSet filtra a mano: un ViewSet nuevo que olvide el filtro filtra datos entre organizaciones.
7. `MetaWebhookView` sin `webhook_token` busca entre todos los canales activos de Meta.

## 3. Decisiones de diseño (confirmar antes de empezar)

D1. **Aislamiento: base de datos compartida, filtro por `organizacion_id`.** No esquemas por organización ni una base de datos por organización. Es lo que el código ya hace y es lo más barato de operar. Se refuerza con un manager que filtra por defecto (ver fase 2).

D2. **Administrador de plataforma = `is_superuser=True` y `organizacion=NULL`.** Reutiliza los campos existentes. Un `is_superuser` con organización pasa a ser un administrador de esa organización (hoy ya se comporta así). Se añade la propiedad `User.es_admin_plataforma`.

D3. **Resolución de la organización antes del login: por dominio.** Modelo `OrganizationDomain(dominio único, organizacion)`. Alternativa más simple: slug en la URL (`/o/<slug>/login`). Se recomienda dominio/subdominio, con slug como respaldo para desarrollo.

D4. **Correo único global** (se mantiene). Una persona pertenece a una sola organización. Si más adelante hace falta pertenecer a varias, es un cambio aparte.

D5. **Claves compartidas.** `FIELD_ENCRYPTION_KEY` y `DJANGO_SECRET_KEY` siguen siendo globales. Las credenciales de cada canal ya se guardan cifradas por canal.

## 4. Fases

### Fase 0: Auditoría de fugas (sin cambios de comportamiento)
- Listar todos los ViewSets, APIViews, tareas `procrastinate` y comandos, y marcar cuáles filtran por organización.
- Revisar `apps/inbox`, `apps/flows`, `apps/social`, `apps/importacion`, `apps/migracion`, `apps/campaigns` (falta confirmar: no se revisaron en la primera pasada).
- Revisar `backup_views.py`, el almacenamiento de `media/` (volumen local, sin prefijo por organización) y las tareas `procrastinate` periódicas.
- Revisar los mecanismos que viven en PostgreSQL y pueden mezclar organizaciones: canales `LISTEN/NOTIFY` del SSE (el nombre del canal o el payload debe incluir la organización y el endpoint SSE debe filtrar), claves de `DatabaseCache` (prefijo por organización) y búsqueda de embeddings RAG en `pgvector` (filtro por `organizacion_id` en cada consulta).
- Revisar si hay credenciales de Meta/Evolution a nivel de entorno compartidas entre canales (app secret para la firma HMAC).
- Salida: tabla en este documento con cada punto de entrada y su estado.

### Fase 1: Modelo de datos
- `Organization`: añadir `slug` (único), `estado` (`activa`, `suspendida`) y `creada_en`. Mantener `activo` o migrarlo a `estado` (decidir en la fase 0).
- `OrganizationDomain` nuevo.
- Migración de datos: la organización existente recibe `slug` y un dominio.
- `User.es_admin_plataforma`.
- Constraint: un usuario sin organización solo puede ser `is_superuser`.

### Fase 2: Aislamiento reforzado
- Mixin/manager `OrgScopedManager` que recibe la organización del contexto de la petición (middleware que guarda `request.organizacion` y un `contextvar`).
- Migrar los ViewSets al ViewSet base común. Eliminar los filtros manuales repetidos.
- Quitar la creación implícita de `Organization` en `_get_org`: sin organización, 403.
- Webhook de Meta: exigir `webhook_token` en `post` y `get`. Mantener compatibilidad con la URL antigua solo si hay una única organización, o migrar los canales existentes a URL con token.
- Bloquear a usuarios de organizaciones `suspendida` en login, refresh de JWT y webhooks.

### Fase 3: Resolución de marca y login por organización
- `PublicBrandingView`: resolver por `Host` (D3) y devolver 404 si el dominio no existe.
- Frontend: el login y el layout cargan la marca de esa organización.
- JWT: incluir `org_id` en el token y verificar que coincide con `user.organizacion_id`.

### Fase 4: Administración de plataforma (API)
Prefijo `/api/plataforma/`, solo `es_admin_plataforma`:
- CRUD de organizaciones: crear, editar, suspender/reactivar. Sin borrado físico en la primera versión.
- Crear organización en una sola transacción: organización, roles por defecto (reutilizar `seed_permisos` / plantilla de roles), departamento por defecto, tablero predeterminado y primer usuario administrador con contraseña temporal.
- Gestión de dominios por organización.
- Métricas por organización: usuarios, canales, conversaciones del mes, consumo de IA (hay `estado_consumo` en `ai_engine`).
- "Entrar como" una organización para soporte: token con `org_id` forzado, auditado en `registrar_evento_seguridad` y de duración corta.
- Comando `crear_organizacion` equivalente, para operación por consola.
- Permisos nuevos `plataforma:organizacion:ver` y `plataforma:organizacion:gestionar`, sembrados con `seed_permisos` y verificados con `bun run check:permisos`. Solo se conceden a `es_admin_plataforma`, nunca a roles de organización.
- Tras cambiar serializers/endpoints: regenerar `backend/openapi/crm.json` y ejecutar `bun run tipos:crm`.

### Fase 5: Administración de plataforma (frontend)
- Fechas en `dd/mm/yyyy`, `Skeleton` en cargas y errores por `utils/apiError.ts` y `utils/notify.ts`.
- Sección `/plataforma` visible solo para administradores de plataforma: lista de organizaciones, formulario de alta, detalle (dominios, usuarios, uso), botón de suspender.
- Indicador visible cuando se está en modo "entrar como".

### Fase 6: Pruebas y endurecimiento
- Test de SSE, caché y RAG: un evento, una clave o un fragmento de A no llega a B.
- Test parametrizado: para cada endpoint listado en la fase 0, un usuario de la organización B no puede leer, editar ni borrar objetos de la organización A (esperar 404).
- Test de webhooks: un token de A nunca crea mensajes en B.
- Test de suspensión y de creación de organización.
- Test de login por dominio.
- Actualizar `seed_admin` y `seed_demo` para aceptar `--organizacion`.
- Documentar en `docs/` el alta de una organización y el despliegue con varios dominios (proxy inverso, `ALLOWED_HOSTS`, `CORS`).

## 5. Orden y dependencias

Verificación: `cd backend && uv run python -m pytest`, `bun run typecheck`, `bun run lint`, `bun run check:permisos`.

Fase 0 → 1 → 2 → 3 (en paralelo con 4) → 5 → 6. Los tests de la fase 6 se van escribiendo a medida que se cierra cada fase, no al final.

Reparto sugerido con Gemini: Claude toma las fases 0, 1 y 2 (revisión de seguridad y modelo). Gemini toma la 5 (frontend) cuando la API de la fase 4 esté estable. Las fases 3, 4 y 6 se hacen en pareja.

## 6. Riesgos

- **Fuga entre organizaciones** si queda un endpoint sin filtrar: lo cubre la fase 0 y la prueba parametrizada de la fase 6.
- **Webhooks Meta existentes** configurados sin token en la URL: hay que migrarlos antes de exigir el token.
- **Admin de plataforma comprometido** da acceso a todo: exigir TOTP (ya existe `TOTPDevice`) para `es_admin_plataforma` y auditar cada acción.
- **Fuga por canales no obvios** (SSE, caché, RAG, `media/`): son los que más fácilmente escapan al filtro de los ViewSets.
- **Cuota y rendimiento compartidos:** una organización con mucho tráfico afecta a las demás. Los límites por organización quedan fuera de este plan.

## 7. Fuera de alcance

Facturación, límites por plan, base de datos por organización, un usuario en varias organizaciones, dominios propios con certificados automáticos.

---

## 8. Resultados de la Fase 0: Auditoría de fugas entre organizaciones

Auditoría de solo lectura realizada sobre todas las apps activas (`ai_engine`, `campaigns`, `channels`, `contacts`, `core`, `crm`, `flows`, `importacion`, `inbox`, `social`), mecanismos transversales en PostgreSQL y configuración de despliegue.

> **Nota sobre `apps/migracion`:** el directorio `backend/apps/migracion/` no contiene código fuente `.py` ni figura en `INSTALLED_APPS`; solo conserva archivos `.pyc` residuales en `__pycache__` de antes de renombrarse a `apps/importacion`.
> **Nota transversal sobre `organizacion_id=None` (D2):** hoy ningún middleware bloquea a usuarios sin organización en los endpoints de negocio. Un usuario con `organizacion=None` (como será `es_admin_plataforma`) puede: (a) caer a la organización 1 en `OrganizationConfigView`, (b) ver registros huérfanos con `organizacion=NULL` en `UserViewSet`, `SecurityAuditLogViewSet` y `WebhookEventLogViewSet`, o (c) provocar errores 500 (`IntegrityError`/`AttributeError`) en vistas y serializers que asumen `request.user.organizacion` no nulo.

### 8.1 Inventario de puntos de entrada

| Punto de entrada (`archivo:línea`) | Qué expone | Filtra por org | Severidad | Hallazgo / detalle |
|---|---|---|---|---|
| **Infraestructura y `config/`** | | | | |
| `backend/config/urls.py:10` (`admin.site.urls`) | Panel Django Admin (`/admin/`) sobre todos los modelos | no | Crítica | Diseñado para plataforma, pero `seed_admin.py:31` asigna `is_staff=True` e `is_superuser=True` a un usuario con organización, permitiéndole ver y editar datos de todas las organizaciones. |
| `backend/config/urls.py:11-12` (`SpectacularAPIView`, `SpectacularSwaggerView`) | Esquema OpenAPI (`/api/schema/`, `/api/docs/`) | sí (N/A) | N/A | Requiere autenticación por defecto (`settings.py:168`); solo expone metadatos estáticos de la API. |
| `backend/config/urls.py:26-27`, `backend/config/settings.py:150-151`, `backend/apps/core/models.py:23-25,160`, `backend/apps/inbox/models.py:249`, `backend/apps/channels/email.py:661`, `backend/apps/social/models.py:95` | Volumen `media/` (`/media/`): logos (`branding/`), avatares (`avatars/`), adjuntos de inbox (`inbox/attachments/%Y/%m/`), adjuntos de correo (`inbox/attachments/email/%Y/%m/`) y adjuntos sociales (`social/%Y/%m/`) | no | Alta | Ninguna ruta incluye prefijo `org_<id>/` y no existe vista autenticada para adjuntos privados de inbox/correo; en `DEBUG` se sirven directo con `static()`. **Sin verificar** el proxy inverso de producción (nginx/caddy) porque no forma parte del repositorio. |
| `backend/config/settings.py:119-131`, `backend/apps/core/throttles.py:4`, `backend/apps/channels/throttles.py:5-47` | `DatabaseCache` (`django_cache`) usada por los throttles DRF (`anon`, `user`, `login`, `webhook`, `webchat`, `email_test`) | no | Media | El código no guarda datos de negocio en `cache`, solo contadores de rate-limit. Sin embargo, `WebhookRateThrottle` (`channels/throttles.py:14-16`) agrupa solo por IP origen: Meta/Evolution comparten IPs entre organizaciones, permitiendo que una org agote el límite (`120/min`) de las demás. Tampoco hay prefijo de organización si luego se cachean objetos. |
| **App `core`** | | | | |
| `backend/apps/core/views.py:64` (`HealthView`) | `GET /api/core/health/` (salud BD, `app_env`, `outbound_mode`) | sí (N/A) | N/A | Endpoint técnico público sin datos de organizaciones. |
| `backend/apps/core/views.py:86` (`PublicBrandingView`) | `GET /api/core/branding/` (marca pública del login) | no | Alta | Devuelve siempre `Organization.objects.filter(activo=True).order_by("id").first()` y crea una `Organization` vacía si no existe (`views.py:92-94`). No resuelve por dominio ni slug. |
| `backend/apps/core/views.py:99` (`OrganizationConfigView`) | `GET/PATCH /api/core/organizacion/` (identidad/marca de la org) | parcial | Alta | Si `user.organizacion_id` es `None`, `_get_org()` (`views.py:107-111`) cae a la primera organización activa o crea una nueva; un usuario sin organización puede leer/sobrescribir la marca de la org 1. |
| `backend/apps/core/views.py:139` (`LoginView`) | `POST /api/core/auth/login/` (JWT + 2FA) | parcial | Alta | Autentica por correo único global (D4), pero no rechaza usuarios de organizaciones suspendidas/inactivas, no valida correspondencia con dominio/slug ni incluye `org_id` en el JWT. |
| `backend/apps/core/views.py:249` (`RefreshTokenView`) | `POST /api/core/auth/refresh/` (rotación JWT) | parcial | Alta | Comprueba `user.is_active`, pero no valida que `user.organizacion` siga activa/no suspendida ni comprueba `org_id` del token. |
| `backend/apps/core/views.py:278` (`LogoutView`) | `POST /api/core/auth/logout/` | sí | N/A | Opera sobre el token recibido del usuario autenticado (nota menor: no verifica que el refresh token pertenezca a `request.user` antes de ponerlo en lista negra). |
| `backend/apps/core/views.py:293` (`LogoutAllSessionsView`) | `POST /api/core/auth/logout-all/` | sí | N/A | Revoca únicamente `OutstandingToken` de `request.user`. |
| `backend/apps/core/views.py:308` (`MeView`) | `GET/PATCH /api/core/auth/me/` | sí | N/A | Lee y edita campos acotados de `request.user`. |
| `backend/apps/core/views.py:328` (`ChangePasswordView`) | `POST /api/core/auth/change-password/` | sí | N/A | Cambia contraseña y revoca sesiones de `request.user`. |
| `backend/apps/core/views.py:352` (`TwoFASetupView`) | `POST /api/core/auth/2fa/setup/` | sí | N/A | Configura `TOTPDevice` de `request.user`. |
| `backend/apps/core/views.py:379` (`TwoFAConfirmView`) | `POST /api/core/auth/2fa/confirm/` | sí | N/A | Confirma `TOTPDevice` de `request.user`. |
| `backend/apps/core/views.py:406` (`TwoFADisableView`) | `POST /api/core/auth/2fa/disable/` | sí | N/A | Desactiva `TOTPDevice` de `request.user`. |
| `backend/apps/core/views.py:426` (`PermissionCatalogView`) | `GET /api/core/permisos/` | parcial | Media | Devuelve todos los `PermissionCode.objects.all()`; incluye `core:respaldo:ver` y en Fase 4 expondría permisos `plataforma:*` a administradores de organización si no se filtran. |
| `backend/apps/core/views.py:435` (`RoleViewSet`) | CRUD `/api/core/roles/` | parcial | Media | Filtra queryset y creación por `organizacion_id`, pero `RoleSerializer.permisos_codigos` (`core/serializers.py:125-131`) acepta cualquier `PermissionCode` del catálogo (en Fase 4 permitiría auto-asignar `plataforma:*` si no se restringe). Error 500 si `organizacion_id=None`. |
| `backend/apps/core/views.py:488` (`DepartmentViewSet`) | CRUD `/api/core/departamentos/` | sí | Baja | Filtra por `organizacion_id` y asigna `organizacion` al crear; requiere bloqueo 403 si `organizacion_id=None`. |
| `backend/apps/core/views.py:515` (`UserViewSet`) | CRUD `/api/core/usuarios/` + `desbloquear` | parcial | Media | Filtra por `organizacion_id` y `UserSerializer` (`core/serializers.py:229-244`) valida `rol` y `departamentos_ids` cuando `organizacion_id` no es nulo; si `organizacion_id=None`, lista todos los usuarios sin organización y omite esas validaciones. |
| `backend/apps/core/views.py:608` (`SecurityAuditLogViewSet`) | Lectura `/api/core/auditoria/` | parcial | Baja | Filtra por `organizacion_id`; si `organizacion_id=None` devuelve todos los eventos huérfanos (`organizacion=NULL`, como intentos de login fallidos de cualquier correo). |
| `backend/apps/core/backup_views.py:154` (`BackupStatusView`) | `GET /api/core/respaldos/` (listado de respaldos globales en `BACKUP_DIR`) | no | Alta | Expone nombre de BD compartida, versión de PostgreSQL, nombres, tamaños y hashes SHA-256 de volcados globales de todas las organizaciones. Además, `core:respaldo:ver` se concede por defecto al rol `Administrador` de toda organización (`permissions_catalog.py:71,79`). |
| `backend/apps/core/management/commands/seed_permisos.py:7` | Comando `seed_permisos` | no | Media | Hardcodea `Organization.objects.get_or_create(id=1)` (`seed_permisos.py:26`) y solo siembra roles/áreas para la organización 1. |
| `backend/apps/core/management/commands/seed_admin.py:9` | Comando `seed_admin` | no | Alta | Usa la primera organización activa sin `--organizacion`, concede `is_staff=True` e `is_superuser=True`, y si el usuario ya existía con `organizacion=None` (p. ej. admin de plataforma) lo sobrescribe a la org 1 (`seed_admin.py:44-45`). |
| `backend/apps/core/management/commands/seed_demo.py:41` | Comando `seed_demo` (bloqueado en producción) | parcial | Baja | Usa la primera organización activa sin `--organizacion` (`seed_demo.py:52`) y en `--reset` (`seed_demo.py:125`) borra `User` `demo.*@example.org` sin filtrar por `organizacion=self.org`. |
| **App `contacts`** | | | | |
| `backend/apps/contacts/views.py:146` (`AlliedOrganizationViewSet`) | CRUD `/api/contacts/organizaciones-aliadas/` | sí | Baja | Filtra por `organizacion_id` y valida campos dinámicos por org; falta 403 si `organizacion=None`. |
| `backend/apps/contacts/views.py:185` (`ContactTagViewSet`) | CRUD `/api/contacts/etiquetas/` | sí | Baja | Filtra y crea por `organizacion_id`; falta 403 si `organizacion=None`. |
| `backend/apps/contacts/views.py:212` (`CustomFieldDefinitionViewSet`) | CRUD `/api/contacts/campos-dinamicos/` | sí | Baja | Filtra y crea por `organizacion_id`; falta 403 si `organizacion=None`. |
| `backend/apps/contacts/views.py:242` (`ContactViewSet`) | CRUD `/api/contacts/contactos/` + `restaurar`, `360`, `habeas-data`, `exportar`, `plantilla-importacion`, `importar`, `exportar-datos` | sí | Baja | Queryset, acciones, import/export y `ContactSerializer` (`organizacion_aliada`, `propietario`, `etiquetas_ids`, campos dinámicos) aislados por `organizacion_id`. Nota menor: `habeas_services.py:581,623` actualiza `FlowRun.objects.filter(contacto_id=contact.id)` sin añadir `flow__organizacion_id=contact.organizacion_id`. |
| `backend/apps/contacts/views.py:542` (`HabeasDataRequestViewSet`) | `/api/contacts/solicitudes-habeas-data/` + `resumen`, `aprobar`, `rechazar`, `cancelar`, `ejecutar`, `descargar` | sí | Baja | Queryset, `resumen` y `validate_contacto` filtran por `organizacion_id`; falta 403 si `organizacion=None`. |
| `backend/apps/contacts/services.py:478` (`etiquetar_contacto`) | Servicio interno invocado por `flows.engine.RealIO` | no | Crítica | Busca `Contact.objects.filter(pk=contacto_id).first()` sin recibir ni validar `organizacion_id` del flujo; explotable vía `ProcesarEventoView` para etiquetar contactos de otra organización. |
| **App `crm`** | | | | |
| `backend/apps/crm/views.py:101` (`BoardViewSet`) | CRUD `/api/crm/tableros/` + `reordenar-etapas`, `kanban` | sí | Baja | Filtra tablero, casos y `departamento_responsable` por `organizacion_id`; falta 403 si `organizacion=None`. |
| `backend/apps/crm/views.py:218` (`BoardStageViewSet`) | CRUD `/api/crm/etapas/` | sí | Baja | Filtra por `tablero__organizacion_id` y `validate_tablero` valida la organización. |
| `backend/apps/crm/views.py:251` (`ActivityTypeViewSet`) | CRUD `/api/crm/tipos-actividad/` | sí | Baja | Filtra y crea por `organizacion_id`. |
| `backend/apps/crm/views.py:276` (`CaseViewSet`) | CRUD `/api/crm/casos/` + `mover-etapa`, `derivar`, `derivaciones`, `chatter`, `notas`, `actividades`, `calendario` | parcial | Baja | Todas las consultas, acciones y FKs del serializer filtran por `organizacion_id`; único hueco menor: `CaseSerializer.conversacion_id` (`crm/serializers.py:354`) acepta cualquier entero sin comprobar pertenencia a la organización. |
| `backend/apps/crm/views.py:611` (`CaseActivityViewSet`) | CRUD `/api/crm/actividades/` + `resumen-semaforo`, `completar`, `cancelar` | sí | Baja | Filtra queryset/resumen y valida `caso`, `tipo` y `asignado_a` por `organizacion_id`. |
| `backend/apps/crm/views.py:765` (`CaseNoteViewSet`) | CRUD `/api/crm/notas/` | sí | Baja | Filtra queryset y valida `caso` y `menciones_ids` por `organizacion_id`. |
| `backend/apps/crm/management/commands/seed_crm_base.py:7` | Comando `seed_crm_base` | parcial | Baja | Recorre todas las `Organization.objects.filter(activo=True)` sin opción `--organizacion` (idempotente, pero depende de `activo` y actúa sobre todas a la vez). |
| **App `ai_engine`** | | | | |
| `backend/apps/ai_engine/views.py:83` (`AIProviderViewSet`) | CRUD `/api/ia/proveedores/` + `probar` | sí | Baja | Hereda de `OrgScopedViewSet`; `validate_nombre` filtra por org. |
| `backend/apps/ai_engine/views.py:113` (`AITaskRouteViewSet`) | CRUD `/api/ia/rutas/` | sí | Baja | Hereda de `OrgScopedViewSet`; valida `proveedor` y `fallback_proveedor` por `org.id` (500 si `org=None`). |
| `backend/apps/ai_engine/views.py:123` (`AIPromptViewSet`) | CRUD `/api/ia/prompts/` | sí | Baja | Hereda de `OrgScopedViewSet`; `validate_clave` filtra por org. |
| `backend/apps/ai_engine/views.py:130` (`AIUsageViewSet`) | `GET /api/ia/uso/` | sí | Baja | Filtra por `organizacion_id`. |
| `backend/apps/ai_engine/views.py:148` (`KnowledgeDocumentViewSet`) | CRUD `/api/ia/conocimiento/` + `reindexar`, `buscar` | sí | Baja | Hereda de `OrgScopedViewSet`; `buscar` pasa `request.user.organizacion`. |
| `backend/apps/ai_engine/views.py:207` (`SimuladorView`) | `POST /api/ia/simulador/` | sí | Baja | Filtra proveedor y prompt por `request.user.organizacion`. |
| `backend/apps/ai_engine/views.py:252` (`TranscribirView`) | `POST /api/ia/transcribir/` | sí | Baja | Ejecuta bajo `request.user.organizacion`. |
| `backend/apps/ai_engine/views.py:266` (`OcrView`) | `POST /api/ia/ocr/` | sí | Baja | Ejecuta bajo `request.user.organizacion`. |
| `backend/apps/ai_engine/views.py:282` (`ConsumoView`) | `GET /api/ia/consumo/` | sí | Baja | Filtra `AIProviderConfig` por `organizacion_id`. |
| `backend/apps/ai_engine/views.py:291` (`FuncionesView`) | `GET /api/ia/funciones/` | sí (N/A) | N/A | Catálogo estático de funciones y tipos de proveedor. |
| `backend/apps/ai_engine/views.py:302` (`AIReportViewSet`) | `/api/ia/reportes/` + `generar` | sí | Baja | Filtra queryset y valida `Channel` en `generar` por `organizacion_id`. |
| `backend/apps/ai_engine/services.py:220` (`buscar_conocimiento` — RAG `pgvector`) | Búsqueda vectorial de `KnowledgeChunk` por `CosineDistance` | sí | N/A | Filtra explícitamente `KnowledgeChunk.objects.filter(documento__organizacion=org, documento__estado=INDEXADO)`. Nota operativa: el índice HNSW `ai_chunk_embedding_hnsw` (`0002_pgvector_embeddings.py:16`) es global sin partición por org; no filtra datos entre orgs, pero el post-filtrado puede reducir recall cuando haya muchas organizaciones. |
| `backend/apps/ai_engine/tasks.py:6`, `backend/apps/ai_engine/reports.py:108` (`ia.reportes_semanales`) | Tarea periódica Procrastinate (`0 6 * * 1`, cola `flujos`) | parcial | Media | Cada reporte filtra mensajes por `canal.organizacion`, pero `Channel.objects.filter(activo=True)` (`reports.py:111`) no excluye organizaciones suspendidas/inactivas, generando consumo de IA para orgs suspendidas. |
| **App `flows`** | | | | |
| `backend/apps/flows/views.py:31` (`FlowViewSet`) | CRUD `/api/flujos/flujos/` + `versiones`, `version`, `publicar`, `desactivar`, `restaurar`, `validar`, `simular`, `ejecuciones` | parcial | Baja | Queryset y creación filtran por `organizacion_id`, pero `validar_grafo()` (`flows/graph.py:25-64`) no verifica que `area_id` de los nodos `derivar` pertenezca a la organización del flujo (falla en runtime al ejecutar). |
| `backend/apps/flows/views.py:173` (`FlowRunViewSet`) | Lectura `/api/flujos/ejecuciones/` | sí | Baja | Filtra por `flow__organizacion_id`. |
| `backend/apps/flows/views.py:191` (`CatalogoView`) | `GET /api/flujos/catalogo/` | sí (N/A) | N/A | Catálogo estático de tipos de nodo y operadores. |
| `backend/apps/flows/views.py:199` (`ProcesarEventoView`) | `POST /api/flujos/procesar-evento/` | no | Crítica | Acepta `contacto_id` y `conversacion_id` arbitrarios sin verificar pertenencia a `request.user.organizacion` (`views.py:209-211`). `RealIO` (`flows/engine.py:56-68`) dispara `enviar_mensaje_flujo`, `etiquetar_contacto` y `derivar_conversacion` solo por PK, permitiendo inyectar mensajes, derivar conversaciones y etiquetar contactos de otra organización. |
| `backend/apps/flows/tasks.py:7` (`flows.ejecutar_run`) | Tarea Procrastinate (cola `flujos`) que avanza o reanuda `FlowRun` | parcial | Alta | No verifica que `run.flow.organizacion` siga activa/no suspendida antes de reanudar esperas diferidas, ni pasa `organizacion_id` a las llamadas de `RealIO`. |
| **App `channels`** | | | | |
| `backend/apps/channels/views.py:91` (`ChannelViewSet`) | CRUD `/api/channels/canales/` + `probar`, `conectar-qr`, `estado-conexion`, `registrar-webhook`, `desconectar`, `webhook-info` | parcial | Crítica | Queryset y `departamento_default` filtran por `organizacion_id`. **Fuga crítica en `whatsapp_qr` (Evolution):** `EVOLUTION_API_URL` y `EVOLUTION_API_KEY` son compartidos a nivel de entorno (`evolution.py:40-44`, `adapters.py:121-124`) y `Channel.external_id` es editable sin unicidad ni prefijo por org (`models.py:79-86`). Si Org B crea un canal con `external_id="crm_wa_<id_org_A>"` y llama a `conectar-qr`, Evolution responde 403 y `create_instance()` (`evolution.py:105-108`) sobrescribe el webhook de esa instancia apuntándolo a Org B, secuestrando el WhatsApp QR de Org A (recepción, envío y `desconectar`). |
| `backend/apps/channels/views.py:493` (`OutboundCaptureViewSet`) | Lectura `/api/channels/capturas/` | sí | Baja | Filtra por `organizacion_id`. |
| `backend/apps/channels/views.py:518` (`WebhookEventLogViewSet`) | Lectura `/api/channels/webhook-logs/` | parcial | Baja | Filtra por `organizacion_id`; si `organizacion_id=None` expone logs huérfanos (`organizacion=NULL`) creados por `MetaWebhookView` sin token (`views.py:664`). |
| `backend/apps/channels/views.py:540` (`MetaWebhookView`) | `GET/POST /api/channels/webhooks/meta/` y `/api/channels/webhooks/meta/<webhook_token>/` | no (sin token) / parcial (con token) | Crítica | **Sin `webhook_token`:** `GET` (`views.py:547-577`) recorre todos los canales Meta activos de todas las orgs para comparar `verify_token`; `POST` (`views.py:653-676`) busca `(tipo, external_id)` globalmente entre todas las orgs (sin unicidad) y graba logs huérfanos si no coincide. **Con `webhook_token`:** aísla por token y valida HMAC con `channel.app_secret` propio, pero no bloquea organizaciones suspendidas. |
| `backend/apps/channels/views.py:780` (`EvolutionWebhookView`) | `POST /api/channels/webhooks/evolution/<webhook_token>/` | parcial | Media | Resuelve canal por `webhook_public_token` y valida `x-webhook-secret` (derivado por canal) o HMAC `app_secret`, pero no rechaza organizaciones suspendidas. |
| `backend/apps/channels/views.py:926` (`WebchatWebhookView`) | `GET/POST /api/channels/webhooks/webchat/<webhook_token>/mensaje(s)/` | parcial | Media | Resuelve por `webhook_public_token` y filtra `Conversation` por `channel.organizacion`, pero no rechaza organizaciones suspendidas. |
| `backend/apps/channels/views.py:1035` (`TelegramWebhookView`) | `POST /api/channels/webhooks/telegram/<webhook_token>/` | parcial | Media | Resuelve por `webhook_public_token` y valida `X-Telegram-Bot-Api-Secret-Token` contra `channel.app_secret`, pero no rechaza organizaciones suspendidas. |
| `backend/apps/channels/views.py:1170` (`EmailAccountViewSet`) | CRUD `/api/channels/correo/cuentas/` + `probar`, `sincronizar`, `oauth/iniciar`, `oauth/callback` | sí | Baja | Filtra queryset y valida `canal` y `departamento_default`; `oauth_state` se guarda cifrado en el propio registro `EmailAccount`. |
| `backend/apps/channels/views.py:1334` (`EmailTemplateViewSet`) | CRUD `/api/channels/correo/plantillas/` + `render` | sí | Baja | Filtra queryset, `departamento` y `Conversation` en `render` por `organizacion_id`. |
| `backend/apps/channels/views.py:1402` (`EmailUnsubscribeView`) | `GET/POST /api/channels/correo/baja/<token>/` | sí | N/A | Token firmado (`email.py:344-385`) contiene `organizacion_id` y aplica `OPT_OUT` solo en esa organización. |
| `backend/apps/channels/views.py:1444` (`EmailPushWebhookView`) | `GET/POST /api/channels/webhooks/email/<webhook_token>/` | parcial | Media | Resuelve por `webhook_public_token`, pero no bloquea organizaciones suspendidas, no valida firma/JWT de Pub/Sub ni `clientState` de Graph (marca `firma_valida=True`), y hace eco de `?validationToken=` sin comprobar que `webhook_token` exista. |
| `backend/apps/channels/tasks.py:8` (`channels.sincronizar_cuenta_correo`) | Tarea Procrastinate (cola `canales`) para sincronizar una cuenta | parcial | Media | Filtra `activo=True, canal__activo=True`, pero no excluye organizaciones suspendidas. |
| `backend/apps/channels/tasks.py:21` (`channels.sincronizar_cuentas_correo`) | Tarea periódica Procrastinate (`*/5 * * * *`, cola `canales`) | parcial | Media | Recorre todas las `EmailAccount` activas sin excluir organizaciones suspendidas. |
| **App `inbox`** | | | | |
| `backend/apps/inbox/views.py:42` (`InboxHealthView`) | `GET /api/inbox/health/` (salud BD, Procrastinate, SSE) | sí (N/A) | N/A | Endpoint técnico público sin datos de organizaciones. |
| `backend/apps/inbox/views.py:85` (`ConversationViewSet`) | CRUD `/api/inbox/conversaciones/` + `resumen`, `mensajes`, `leer`, `asignar`, `pausar-bot`, `reanudar-bot`, `resolver`, `reabrir`, `notas` | parcial | Baja | Queryset, visibilidad por permisos/áreas y validadores de `canal`, `departamento`, `asignado_a` y `menciones_ids` filtran por `organizacion_id`; único hueco menor: `ConversationSerializer.contacto_id_ref` (`inbox/serializers.py:261`) es entero libre editable sin comprobar pertenencia a la org. |
| `backend/apps/inbox/views.py:462` (`QuickReplyViewSet`) | CRUD `/api/inbox/respuestas-rapidas/` + `render` | sí | Baja | Filtra queryset, `departamento` y `Conversation` en `render` por `organizacion_id`. |
| `backend/apps/inbox/views.py:527` (`SLAPolicyViewSet`) | CRUD `/api/inbox/sla-policies/` | sí | Baja | Filtra queryset y valida `departamento` por `organizacion_id`. |
| `backend/apps/inbox/views.py:550` (`ACDRuleViewSet`) | CRUD `/api/inbox/acd-rules/` | sí | Baja | Filtra queryset y valida `departamento` y `canal` por `organizacion_id`. |
| `backend/apps/inbox/sse.py:204`, `backend/apps/inbox/realtime.py:26-144` (`inbox_sse_stream_view` — SSE `LISTEN/NOTIFY`) | `GET /api/inbox/stream/` (tiempo real PostgreSQL `LISTEN/NOTIFY` y bus local) | parcial | Media | Aísla bien el canal PG (`inbox_org_<organizacion_id>`, regex `^inbox_org_\d+$`), incluye `organizacion_id` en el payload y rechaza `organizacion_id=None`. Falta: (1) bloquear organizaciones suspendidas al autenticar (`sse.py:41`), (2) validar `org_id` del JWT en Fase 3, y (3) comprobar `envelope.get("organizacion_id") == organizacion_id` en `_event_visible_to_user` (`sse.py:52`) como defensa en profundidad. |
| `backend/apps/inbox/services.py:692,703` (`enviar_mensaje_flujo`, `derivar_conversacion`) | Servicios invocados por `flows.engine.RealIO` | no | Crítica | Buscan `Conversation.objects.get(pk=conversacion_id)` sin recibir ni validar `organizacion_id` del flujo; explotables vía `ProcesarEventoView` para escribir o derivar conversaciones de otra organización. |
| **App `campaigns`** | | | | |
| `backend/apps/campaigns/views.py:48` (`TemplateViewSet`) | `/api/campanas/plantillas/` + `sincronizar` | sí | Baja | Filtra queryset y `Channel` en `sincronizar` por `organizacion_id`. |
| `backend/apps/campaigns/views.py:69` (`CampaignViewSet`) | CRUD `/api/campanas/campanas/` + `lanzar`, `programar`, `pausar`, `cancelar` | sí | Baja | `_OrgViewSet` + `CampaignSerializer.validate` comprueba `canal`, `plantilla` y `etiquetas` por `org.id`. |
| `backend/apps/campaigns/views.py:114` (`SequenceViewSet`) | CRUD `/api/campanas/secuencias/` + `inscribir` | parcial | Alta | Filtra queryset, `inscribir` y `validate_canal` por `organizacion_id`, pero `SequenceStepSerializer` (`campaigns/serializers.py:59-63`) **no valida** que `pasos[*].plantilla` pertenezca a `request.user.organizacion_id`, permitiendo vincular y enviar plantillas de otra organización. |
| `backend/apps/campaigns/views.py:129` (`CsatViewSet`) | `GET/POST /api/campanas/csat/` | sí | Baja | Filtra queryset y `CsatSerializer.validate_conversacion` por `organizacion_id`. |
| `backend/apps/campaigns/views.py:143` (`ConfigView`) | `GET/PUT /api/campanas/configuracion/` | sí | Baja | Usa `request.user.organizacion` (error 500 si `organizacion=None`). |
| `backend/apps/campaigns/views.py:162` (`CsatConfigView`) | `GET/PUT /api/campanas/csat/configuracion/` | sí | Baja | Usa `request.user.organizacion` y valida `plantilla` por org (error 500 si `organizacion=None`). |
| `backend/apps/campaigns/views.py:206,211,216` (`ReporteSLAView`, `ReporteTiemposView`, `ReporteCsatView`) | `GET /api/campanas/reportes/{sla,tiempos-respuesta,csat}/` | sí | Baja | Filtran `Conversation` y `CsatResponse` por `request.user.organizacion`. |
| `backend/apps/campaigns/tasks.py:6` (`campanas.procesar_lote`) | Tarea Procrastinate (cola `campanas`) | parcial | Media | Envía destinatarios de la campaña, pero `procesar_lote()` (`campaigns/services.py:119-124`) no detiene envíos si `campana.organizacion` fue suspendida. |
| `backend/apps/campaigns/tasks.py:13` (`campanas.procesar_secuencias`) | Tarea periódica Procrastinate (`* * * * *`, cola `campanas`) | parcial | Media | `lanzar_programadas()` (`services.py:281`) y `procesar_secuencias()` (`services.py:186`) no filtran por organización activa, manteniendo envíos de orgs suspendidas. |
| **App `social`** | | | | |
| `backend/apps/social/views.py:39` (`CommentViewSet`) | `/api/social/comentarios/` + `ocultar`, `mostrar`, `eliminar`, `responder` | sí | Baja | `_OrgMixin` filtra por `organizacion_id`. |
| `backend/apps/social/views.py:96` (`CommentRuleViewSet`) | CRUD `/api/social/reglas/` | sí | Baja | `_OrgMixin` + `_canal_social` valida pertenencia del canal. |
| `backend/apps/social/views.py:106` (`ScheduledPostViewSet`) | CRUD `/api/social/publicaciones/` + `cancelar`, `publicar-ahora` | sí | Baja | `_OrgMixin` + `_canal_social` valida pertenencia del canal. |
| `backend/apps/social/tasks.py:6` (`social.aplicar_reglas`) | Tarea Procrastinate (cola `social`) | parcial | Media | Filtra reglas por `comentario.organizacion`, pero no valida si la organización fue suspendida (`social/services.py:113-116`). |
| `backend/apps/social/tasks.py:11` (`social.publicar_vencidas`) | Tarea periódica Procrastinate (`* * * * *`, cola `social`) | parcial | Media | `publicar_vencidas()` (`social/services.py:199-203`) no excluye organizaciones suspendidas. |
| **App `importacion` y `migracion`** | | | | |
| `backend/apps/importacion/views.py:12` (`ImportarDatosView`) | `POST /api/importacion/datos/` | sí | Baja | Aplica `request.user.organizacion` en contactos, embudos y reglas (error 500 si `organizacion=None`). |
| `backend/apps/importacion/management/commands/importar_datos.py:9` | Comando `importar_datos` | sí | N/A | Exige `--org-id` y valida que `--usuario-email` pertenezca a esa organización. |
| `backend/apps/migracion/` | Sin endpoints ni código `.py` (solo `__pycache__` residual) | N/A | N/A | App reemplazada por `apps/importacion`. |

### 8.2 Credenciales de entorno (Meta / Evolution) y `MetaWebhookView` sin `webhook_token`

1. **Credenciales Meta en entorno:** verificado mediante búsqueda exhaustiva de `os.getenv`/`os.environ` en `backend/apps/` y `backend/config/`. **No existen credenciales Meta a nivel de entorno**: `access_token`, `app_secret` y `verify_token` se almacenan cifrados por canal en PostgreSQL (`Channel._access_token_enc`, `_app_secret_enc`, `_verify_token_enc`).
2. **Credenciales Evolution en entorno:** **sí son compartidas** — `EVOLUTION_API_URL`, `EVOLUTION_API_KEY` y `EVOLUTION_WEBHOOK_BASE_URL` viven en variables de entorno (`docker-compose.yml:48,81-83`, `apps/channels/evolution.py:40-44`, `apps/channels/adapters.py:121-124`) y se usan como respaldo siempre que un canal `whatsapp_qr` no define `access_token`. Dado que todas las organizaciones comparten la misma instancia del servicio `evolution` y `Channel.external_id` es libre, cualquier organización puede secuestrar la sesión WhatsApp QR de otra (ver fuga #2 abajo). En contraste, el secreto del webhook entrante (`evolution_webhook_secret`) sí es único por canal (HMAC derivado de `SECRET_KEY` y `webhook_public_token`).
3. **`MetaWebhookView` sin `webhook_token` (`GET/POST /api/channels/webhooks/meta/`):**
   - `GET`: `_find_channels_for_verify(None)` (`channels/views.py:547-558`) itera sobre todos los canales Meta activos de todas las organizaciones hasta encontrar el primer `verify_token` coincidente; si dos organizaciones usan el mismo token de verificación o un tercero prueba tokens comunes, la verificación cruza fronteras de organización.
   - `POST`: extrae `(tipo, external_id)` del JSON (`views.py:653-676`) y hace `Channel.objects.filter(tipo=tipo, external_id=ext_id, activo=True).first()` sin filtro de organización ni restricción de unicidad en BD. Además, si ningún canal coincide, registra un `WebhookEventLog` con `organizacion=None` (`views.py:664`).

### 8.3 Decisión para Fase 1: `Organization.activo` vs `estado` y `creado_en`

- **Campo de creación:** `Organization` ya define `creado_en = models.DateTimeField(auto_now_add=True)` en `apps/core/models.py:40` (no crear un duplicado `creada_en`; reutilizar `creado_en`).
- **`activo` vs `estado`:** solo 5 puntos en todo el backend consultan `Organization.activo` (`core/views.py:92,110`, `core/admin.py:11`, `seed_admin.py:18`, `seed_demo.py:52`, `seed_crm_base.py:11`) y ninguno en el frontend (ni `PublicBrandingSerializer` ni `OrganizationSerializer` exponen `activo`). **Recomendación para Fase 1:** reemplazar la columna booleana `activo` por `estado` (`TextChoices`: `activa`, `suspendida`) mediante migración de datos (`activo=True -> "activa"`, `activo=False -> "suspendida"`) y actualizar esas 5 referencias para evitar dos fuentes de verdad contradictorias (`activo=True` con `estado="suspendida"`). Si hiciera falta compatibilidad transitoria en Python, exponer `@property def activo(self) -> bool: return self.estado == self.Estado.ACTIVA`.

### 8.4 Lista priorizada de fugas reales y arreglo propuesto (para Fases 1 y 2)

1. **[Crítica — Fase 2] Inyección y modificación entre organizaciones vía `ProcesarEventoView` y `RealIO` (`apps/flows/views.py:199`, `apps/flows/engine.py:56-68`, `apps/inbox/services.py:692,703`, `apps/contacts/services.py:478`):**
   - *Problema:* `ProcesarEventoView` acepta cualquier `contacto_id` y `conversacion_id` sin validar organización, y `RealIO` llama a `enviar_mensaje_flujo`, `derivar_conversacion` y `etiquetar_contacto` buscando únicamente por `pk`.
   - *Arreglo propuesto:* validar en `ProcesarEventoView` que `contacto_id` y `conversacion_id` pertenezcan a `request.user.organizacion_id` (400/404 si no); además, como defensa en profundidad, exigir `organizacion_id=run.flow.organizacion_id` en `enviar_mensaje_flujo`, `derivar_conversacion` y `etiquetar_contacto`.

2. **[Crítica — Fases 1 y 2] Secuestro de instancias WhatsApp QR en Evolution API compartido (`apps/channels/views.py:356-393`, `apps/channels/evolution.py:40-45,105-108`, `apps/channels/adapters.py:121-125`, `apps/channels/models.py:79-86`):**
   - *Problema:* `EVOLUTION_API_KEY` global + `external_id` editable sin prefijo/unicidad permiten que Org B apunte al `instance_name` de Org A y al llamar `conectar-qr` (403 -> `set_webhook`) redirija los webhooks de Org A hacia Org B, envíe mensajes desde su sesión o la desconecte.
   - *Arreglo propuesto:* para canales `whatsapp_qr` que usen el Evolution compartido, generar/imponer el nombre de instancia desde el backend con prefijo de organización e identificador inmutable (`org_<org_id>_ch_<channel_id>`), hacerlo de solo lectura en `ChannelSerializer` cuando no se provee `api_base_url`/`access_token` propio, añadir restricción de unicidad `(tipo, external_id)` (parcial para `external_id != ""`) en Fase 1 y nunca sobrescribir el webhook de una instancia cuyo nombre no pertenezca al prefijo de la organización.

3. **[Crítica — Fase 2] `MetaWebhookView` sin `webhook_token` (`apps/channels/views.py:547-577,653-676`):**
   - *Problema:* busca `verify_token` y `(tipo, external_id)` entre todas las organizaciones y crea `WebhookEventLog` huérfanos (`organizacion=None`).
   - *Arreglo propuesto:* exigir `webhook_token` en `GET` y `POST` en despliegues multi-organización (manteniendo la ruta sin token únicamente como compatibilidad si existe exactamente una organización activa, o deshabilitándola tras migrar los canales existentes) y rechazar con 404 sin crear registros huérfanos con `organizacion=None`.

4. **[Crítica — Fases 1 y 2] Acceso global a `/admin/` por administradores de organización (`backend/config/urls.py:10`, `apps/core/management/commands/seed_admin.py:31`):**
   - *Problema:* `seed_admin` asigna `is_staff=True` e `is_superuser=True` al administrador de la organización 1; según D2, solo `es_admin_plataforma` (`is_superuser=True` y `organizacion=None`) debe tener acceso de plataforma.
   - *Arreglo propuesto:* en Fase 1/2 asegurar que los administradores de organización tengan `is_staff=False` (o restringir `admin.site.has_permission` a `user.es_admin_plataforma`) y corregir `seed_admin` para aceptar `--organizacion` o `--plataforma` sin sobrescribir `user.organizacion` de un admin de plataforma existente.

5. **[Alta — Fase 2] Plantillas de otra organización en pasos de secuencias (`apps/campaigns/serializers.py:59-63`):**
   - *Problema:* `SequenceStepSerializer` no valida que `plantilla.organizacion_id == request.user.organizacion_id`.
   - *Arreglo propuesto:* validar `plantilla` en `SequenceStepSerializer` (y en `SequenceSerializer.validate`) comprobando `plantilla.organizacion_id == org_id` y que pertenezca al mismo canal/organización.

6. **[Alta — Fases 2 y 4] Exposición de respaldos globales a administradores de organización (`apps/core/backup_views.py:154`, `apps/core/permissions_catalog.py:71,79`):**
   - *Problema:* `GET /api/core/respaldos/` expone metadatos del servidor compartido (BD, versión PG, archivos y hashes de todas las orgs) y `core:respaldo:ver` se otorga al rol `Administrador` de toda organización.
   - *Arreglo propuesto:* restringir `BackupStatusView` exclusivamente a `es_admin_plataforma` (moverlo o exigir `plataforma:*` en Fase 4) y retirar `core:respaldo:ver` de `ROLES_BASE["Administrador"]`.

7. **[Alta — Fases 2 y 3] `PublicBrandingView` y `OrganizationConfigView._get_org` sin contexto de organización (`apps/core/views.py:86-112`):**
   - *Problema:* `PublicBrandingView` devuelve siempre la org 1 (o crea una vacía) y `OrganizationConfigView._get_org` cae a la org 1 (o crea una vacía) si `user.organizacion_id` es `None`.
   - *Arreglo propuesto:* en Fase 2 eliminar la creación implícita y el fallback en `_get_org` (devolver 403 si `user.organizacion_id` es `None`); en Fase 3 resolver `PublicBrandingView` por `Host` (`OrganizationDomain`) o slug de respaldo (D3) devolviendo 404 si no existe o está suspendida.

8. **[Alta — Fase 2] Falta de bloqueo de organizaciones suspendidas en autenticación, SSE, webhooks y tareas Procrastinate (`core/views.py:139,249`, `inbox/sse.py:41`, `channels/views.py:540-1509`, `ai_engine/reports.py:111`, `flows/tasks.py:7`, `channels/tasks.py:8,21`, `campaigns/services.py:119,182,278`, `social/services.py:113,199`):**
   - *Problema:* suspender una organización no detiene logins, refrescos JWT, streams SSE, recepción de webhooks ni trabajos periódicos/asíncronos de Procrastinate.
   - *Arreglo propuesto:* verificar `organizacion.estado == "activa"` en middleware de contexto (Fase 2), `LoginView`, `RefreshTokenView`, `_authenticate_sse_user`, todos los webhooks (`Meta`, `Evolution`, `Webchat`, `Telegram`, `EmailPush`) y todas las tareas Procrastinate (`ia.reportes_semanales`, `flows.ejecutar_run`, `channels.sincronizar_cuenta(s)_correo`, `campanas.procesar_lote`, `campanas.procesar_secuencias`, `social.aplicar_reglas`, `social.publicar_vencidas`).

9. **[Alta — Fase 2] Almacenamiento `media/` sin prefijo de organización ni control de acceso para adjuntos privados (`core/models.py:23-25,160`, `inbox/models.py:249`, `channels/email.py:661`, `social/models.py:95`):**
   - *Problema:* los archivos se guardan mezclados en rutas compartidas sin `org_<id>/` y los adjuntos de inbox/correo no pasan por control de autorización por organización.
   - *Arreglo propuesto:* usar callables `upload_to` con prefijo `org_<organizacion_id>/...` en los modelos y en `_save_email_attachments`; separar activos públicos (branding, publicaciones para Meta) de adjuntos privados de inbox/correo servidos tras un endpoint autenticado que verifique `organizacion_id` (o firmas temporales por org).

10. **[Media — Fases 2 y 4] Usuarios sin organización (`organizacion_id=None`) y catálogo de permisos (`core/views.py:426-624`, `channels/views.py:518`, `core/serializers.py:125,229`):**
    - *Problema:* hoy los ViewSets con `filter(organizacion_id=None)` listan registros huérfanos (`User`, `SecurityAuditLog`, `WebhookEventLog`) u omiten validaciones en serializers; además, `PermissionCatalogView` y `RoleSerializer` no ocultan ni bloquean permisos exclusivos de plataforma.
    - *Arreglo propuesto:* en Fase 2, el middleware/base `OrgScopedViewSet` rechaza con `403` cualquier petición a endpoints de organización sin `organizacion` activa (salvo `/api/plataforma/` y rutas públicas/auth); en Fase 4, excluir permisos `plataforma:*` de `PermissionCatalogView` y rechazarlos en `RoleSerializer` para usuarios que no sean `es_admin_plataforma`.

11. **[Media — Fase 2] Throttling / `DatabaseCache` compartido entre organizaciones (`channels/throttles.py:5-31`, `core/throttles.py:4`):**
    - *Problema:* `WebhookRateThrottle` usa solo la IP origen, por lo que el tráfico de una org en Meta/Evolution puede provocar `429` a las demás organizaciones.
    - *Arreglo propuesto:* incluir `webhook_token` (o `organizacion_id` resuelta en el request) en `get_cache_key` de `WebhookRateThrottle` y `WebchatRateThrottle`, y definir un helper con prefijo `org:{org_id}:` para cualquier uso futuro de `DatabaseCache`.

12. **[Media — Fase 2] `EmailPushWebhookView` sin validación criptográfica (`apps/channels/views.py:1444-1509`):**
    - *Problema:* marca `firma_valida=True` solo por conocer `webhook_public_token` y responde a `?validationToken=` sin validar el token del canal.
    - *Arreglo propuesto:* validar existencia del canal y estado activo de la organización también en el handshake `validationToken` y verificar `clientState` (Graph) / token de verificación (Pub/Sub) contra un secreto del canal.

13. **[Baja — Fases 2 y 6] Validaciones menores y defensa en profundidad:**
    - Validar `area_id` por organización al publicar grafos en `FlowViewSet.publicar` (`apps/flows/views.py:105`, `apps/flows/graph.py:25`).
    - Validar `CaseSerializer.conversacion_id` (`apps/crm/serializers.py:354`) y `ConversationSerializer.contacto_id_ref` (`apps/inbox/serializers.py:261`) contra `request.user.organizacion_id`.
    - Verificar `envelope.get("organizacion_id") == organizacion_id` dentro de `_event_visible_to_user` (`apps/inbox/sse.py:52`).
    - Añadir `flow__organizacion_id=contact.organizacion_id` al limpiar `FlowRun` en `apps/contacts/habeas_services.py:581,623`.
    - Corregir `seed_permisos`, `seed_crm_base` y `seed_demo` (`--reset` debe filtrar `User` por `organizacion=self.org`) para aceptar `--organizacion` (Fases 1/4/6).
    - Vigilar el índice HNSW global de `pgvector` (`ai_chunk_embedding_hnsw`) cuando crezca el número de organizaciones (evaluar `organizacion_id` denormalizado en `KnowledgeChunk` + `hnsw.iterative_scan` si cae el recall).

---

## Registro de la fase 0

- **Archivos modificados:** únicamente `docs/PLAN_MULTI_ORGANIZACION.md` (sin cambios en código de aplicación ni frontend).
- **Decisiones tomadas:**
  - Se recomienda para la Fase 1 migrar `Organization.activo` a `Organization.estado` (`activa` | `suspendida`) actualizando las 5 referencias del backend y evitando duplicar fuentes de verdad, y reutilizar el campo `Organization.creado_en` ya existente (`apps/core/models.py:40`).
  - Se documentó que `apps/migracion` ya no contiene código fuente (solo `__pycache__` residual; fue sustituida por `apps/importacion`).
  - Se marcó como **sin verificar** únicamente la configuración del proxy inverso de producción para `/media/`, ya que no existe en este repositorio.
- **Pruebas ejecutadas y resultado:**
  - `cd backend && uv run python -m pytest`: **98 passed in 64.85s** (código de salida `0`, línea base verde sin fallos).
  - No se ejecutaron `typecheck`, `lint`, `spectacular` ni `check:permisos` porque no se modificó código backend ni frontend.
- **Pendiente para siguientes fases:**
  - **Fase 1:** añadir `slug` y `estado` en `Organization` (migrando `activo`), crear `OrganizationDomain`, implementar `User.es_admin_plataforma`, constraint de `organizacion=NULL` solo para `is_superuser`, y unicidad parcial `(tipo, external_id)` en `Channel` para evitar colisiones de Evolution/Meta.
  - **Fase 2:** corregir las 13 fugas/huecos priorizados en la sección 8.4 (en especial `ProcesarEventoView`/`RealIO`, secuestro de instancias Evolution, `MetaWebhookView` sin token, `/admin/` con `is_staff`, `SequenceStepSerializer.plantilla`, `BackupStatusView`, bloqueo de orgs suspendidas en auth/SSE/webhooks/Procrastinate y prefijo por org en `media/`).

---

## Registro de la fase 1

- **Archivos modificados y creados:**
  - `backend/apps/core/models.py`: añadidos `Organization.Estado` (`activa`, `suspendida`), `Organization.slug` (único, normalizado a minúsculas y autogenerado si se omite), propiedad de solo lectura `Organization.activo` y constraints `org_slug_no_vacio` y `uniq_org_slug_lower`; creado modelo `OrganizationDomain` (`organizacion`, `dominio` único/normalizado con `DOMAIN_VALIDATOR`, `es_principal`, `creado_en`, `actualizado_en`, `HistoricalRecords` y constraints `org_domain_dominio_no_vacio`, `uniq_org_domain_dominio_lower`, `uniq_org_domain_principal_por_org`); añadidos `User.es_admin_plataforma`, validación en `User.clean()` y `CheckConstraint` `user_sin_organizacion_solo_superuser`.
  - `backend/apps/core/admin.py`: actualizados `OrganizationAdmin` (con `slug`, `estado`, `creado_en` e inline `OrganizationDomainInline`) y `UserAdmin` (columna booleana `Admin plataforma`); registrado `OrganizationDomainAdmin`.
  - `backend/apps/core/views.py`, `backend/apps/core/management/commands/seed_admin.py`, `backend/apps/core/management/commands/seed_demo.py`, `backend/apps/crm/management/commands/seed_crm_base.py`: migradas todas las consultas `Organization.objects.filter(activo=True)` a `Organization.objects.filter(estado=Organization.Estado.ACTIVA)`.
  - `backend/apps/core/management/commands/seed_permisos.py`: asigna `slug="mi-organizacion"`, `estado=Organization.Estado.ACTIVA` y dominio principal `"localhost"` (idempotente) en instalaciones nuevas.
  - `backend/apps/core/migrations/0002_organization_estado_slug_and_domain.py`, `0003_migrate_organization_slug_estado_domain.py`, `0004_finalize_organization_and_user_constraints.py`: migración en 3 pasos (compatible con PostgreSQL y SQLite, reversible) que añade campos/modelo, migra `activo -> estado`, genera `slug` único y dominio por defecto (`localhost` o `DEFAULT_ORGANIZATION_DOMAIN`, con respaldo `<slug>.localhost` si hubiera más de una organización), reasigna usuarios legados huérfanos no superusuarios a la organización activa, elimina la columna `activo` y aplica los constraints definitivos.
  - `backend/apps/core/test_multiorg_models.py`: 17 pruebas nuevas cubriendo `Organization`, `OrganizationDomain`, `User.es_admin_plataforma`, constraints de BD, registro en Django Admin, `seed_permisos` y migración de datos hacia adelante y reversión (`0001_initial <-> 0004`).
  - `docs/PLAN_MULTI_ORGANIZACION.md`: añadida esta sección.
- **Decisiones tomadas:**
  - **Migración de `activo` a `estado`:** siguiendo la recomendación de la Fase 0 (sección 8.3), se reemplazó la columna booleana `Organization.activo` por `Organization.estado` (`activa` | `suspendida`) para evitar dos fuentes de verdad en BD, actualizando las 5 consultas existentes y exponiendo `@property def activo(self) -> bool` como compatibilidad de lectura en Python.
  - **Reutilización de `creado_en`:** `Organization` ya contaba con `creado_en = models.DateTimeField(auto_now_add=True)` (consistente con el resto de modelos del proyecto), por lo que no se creó un campo duplicado `creada_en`.
  - **Dominio por defecto en desarrollo:** la migración de datos y `seed_permisos` asignan `localhost` (o `DEFAULT_ORGANIZATION_DOMAIN` si está configurada y es válida) como dominio principal de la organización existente, evitando romper `docker compose` y el entorno local.
  - **Autogeneración de `slug`:** `Organization.save()` genera un `slug` único a partir de `nombre`/`nombre_corto` cuando no se proporciona explícitamente, preservando compatibilidad con pruebas y creación interna sin relajar la unicidad ni el constraint no-vacío en BD.
  - **Separación en 3 migraciones atómicas (`0002`, `0003`, `0004`):** evita errores de eventos de trigger pendientes en PostgreSQL al combinar `RunPython` con `AlterField`/`RemoveField`/`AddConstraint` sobre la misma tabla.
- **Pruebas ejecutadas y resultado:**
  - `cd backend && uv run python manage.py makemigrations --check --dry-run`: **No changes detected** (código de salida `0`).
  - `cd backend && uv run python manage.py check`: **System check identified no issues (0 silenced)** (código de salida `0`).
  - `cd backend && uv run ruff check` sobre los archivos modificados/creados: **All checks passed!** (código de salida `0`).
  - `cd backend && uv run python manage.py spectacular` comparado con `backend/openapi/crm.json`: sin diferencias (no se modificaron endpoints ni serializers; no fue necesario regenerar tipos de frontend ni ejecutar `check:permisos`).
  - `cd backend && uv run python -m pytest`: **115 passed in 72.38s** (98 existentes + 17 nuevas, código de salida `0`).
- **Pendiente para siguientes fases:**
  - **Fase 2:** implementar `OrgScopedManager`/middleware de contexto, bloquear organizaciones `suspendida` en login/refresh/SSE/webhooks/Procrastinate, cerrar las fugas de la sección 8.4 (incluyendo la unicidad parcial `(tipo, external_id)` y prefijo de instancias Evolution en `apps/channels` junto con su validación de serializer, restringir `/admin/` a `es_admin_plataforma` y eliminar el fallback `_get_org`).
  - **Fase 3 y 4:** exponer `slug`, `estado` y `OrganizationDomain` en serializers/API (regenerando `backend/openapi/crm.json` y `frontend/src/types/crm.api.ts`), resolver `PublicBrandingView` por `Host` + slug de respaldo, y añadir `--organizacion` a comandos seed.

---

## Registro de la fase 2

- **Archivos creados:**
  - `backend/apps/core/tenancy.py`: `contextvar` de organización (`get_current_org_id`, `set_current_org`, `org_context`, `unrestricted_org_context`, `bind_request_org`, `cleanup_request_org`) y `OrgScopedManager`/`OrgScopedQuerySet` (compatible con `RelatedManager` mediante `_org_scoped_field` y método `.unscoped()`/`.for_org()`).
  - `backend/apps/core/middleware.py`: `OrganizationContextMiddleware` para vincular y limpiar siempre `request.organizacion` y el `contextvar` al terminar cada petición.
  - `backend/apps/core/authentication.py`: `OrganizationJWTAuthentication` (bloquea con `403` peticiones JWT de organizaciones suspendidas y vincula el contexto) + extensión OpenAPI `OrganizationJWTScheme`.
  - `backend/apps/core/viewsets.py`: base común `OrgScopedMixin`, `OrgScopedModelViewSet`, `OrgScopedReadOnlyModelViewSet`, `OrgScopedGenericViewSet` y `OrgScopedAPIView`.
  - `backend/apps/core/cache.py`: helpers `org_cache_key` y `OrgCache` con prefijo obligatorio `org:<id>:` sobre `DatabaseCache`.
  - `backend/apps/core/storage.py`: callables `upload_to` prefijados por organización (`org_<id>/branding/`, `org_<id>/avatars/`, `org_<id>/inbox/attachments/`, `org_<id>/social/`), detector `is_private_media_path` y firmas temporales `sign_inbox_attachment`/`verify_inbox_attachment_signature`.
  - `backend/apps/channels/management/commands/migrar_webhooks_meta.py`: comando para rellenar `webhook_public_token` faltantes y listar las URLs tokenizadas `/api/channels/webhooks/meta/<webhook_token>/` a configurar en Meta Developers.
  - Migraciones: `backend/apps/core/migrations/0005_alter_organization_favicon_and_more.py`, `backend/apps/inbox/migrations/0003_alter_message_archivo.py`, `backend/apps/social/migrations/0002_alter_scheduledpost_adjunto.py`, `backend/apps/channels/migrations/0003_channel_uniq_channel_tipo_external_id_non_empty.py`, `backend/apps/channels/migrations/0004_backfill_channel_webhook_tokens.py`.
  - `backend/apps/core/test_multiorg_isolation.py`: 15 pruebas integrales de aislamiento multi-organización de Fase 2.
- **Archivos modificados:**
  - `backend/config/settings.py`: añadidos `OrganizationContextMiddleware`, `OrganizationJWTAuthentication` y bandera de migración `META_WEBHOOK_ALLOW_LEGACY_SINGLE_ORG` (por defecto `False`).
  - `backend/config/urls.py`: en `DEBUG`, `_serve_public_media` bloquea con `403` el acceso directo a adjuntos privados `inbox/attachments/`.
  - `backend/apps/core/permissions.py`, `permissions_catalog.py`, `models.py`, `serializers.py`, `views.py`, `backup_views.py`, `admin.py`, `management/commands/seed_admin.py`, `test_backup_status.py`: añadidos `HasActiveOrganization` e `IsPlatformAdmin`; `OrganizationConfigView._get_org` devuelve `403` sin organización y ya no crea `Organization` implícita; `LoginView` y `RefreshTokenView` rechazan con `403` y auditan organizaciones suspendidas; todos los ViewSets migrados a la base común; `BackupStatusView` y Django `/admin/` restringidos exclusivamente a `es_admin_plataforma`; `core:respaldo:ver` retirado de `ROLES_BASE["Administrador"]`, oculto en `PermissionCatalogView` y rechazado en `RoleSerializer` y `User.has_perm_code` para usuarios de organización; `seed_admin` acepta `--organizacion` y `--plataforma`, asigna `is_staff=False` a admins de organización y no sobrescribe un admin de plataforma existente.
  - `backend/apps/contacts/models.py`, `views.py`, `services.py`, `habeas_services.py`: `OrgScopedManager` en modelos, ViewSets migrados a base común, `etiquetar_contacto` valida `organizacion_id` y estado activo, y limpieza de `FlowRun` en Habeas Data filtrada por `flow__organizacion_id`.
  - `backend/apps/crm/models.py`, `views.py`, `serializers.py`: `OrgScopedManager` (incluyendo `BoardStage` vía `tablero__organizacion_id`), ViewSets migrados a base común y validación de `CaseSerializer.conversacion_id` por organización.
  - `backend/apps/ai_engine/models.py`, `views.py`, `services.py`, `reports.py`: `OrgScopedManager` (incluyendo `KnowledgeChunk` vía `documento__organizacion_id`), ViewSets/APIViews migrados a base común, validación de organización activa en `buscar_conocimiento` (RAG) y exclusión de organizaciones suspendidas en `generar_semanal`.
  - `backend/apps/flows/models.py`, `views.py`, `engine.py`, `graph.py`, `tasks.py`: `OrgScopedManager` (incluyendo `FlowVersion`/`FlowRun` vía `flow__organizacion_id`), ViewSets/APIView migrados, `ProcesarEventoView` valida pertenencia de `contacto_id` y `conversacion_id` (`404`), `RealIO` pasa `organizacion_id`, `validar_grafo` valida `area_id` por organización, y `ejecutar_run_task`/`procesar_evento` omiten organizaciones suspendidas.
  - `backend/apps/channels/models.py`, `serializers.py`, `views.py`, `evolution.py`, `adapters.py`, `throttles.py`, `email.py`, `tasks.py`, `tests.py`: `OrgScopedManager`, restricción parcial única `(tipo, external_id)` no vacío, protección anti-secuestro en Evolution compartido (`org_<org_id>_ch_<channel_id>` inmutable y verificación de prefijo en `403`), `MetaWebhookView` exige `webhook_token` en `GET` y `POST` (sin crear logs huérfanos), bloqueo `403` de organizaciones suspendidas en todos los webhooks (`Meta`, `Evolution`, `Webchat`, `Telegram`, `EmailPush`), validación criptográfica/secreto en `EmailPushWebhookView`, throttles aislados por `webhook_token`/`organizacion_id`, prefijo `org_<id>/` y URLs firmadas para adjuntos de correo, y tareas de correo filtradas por organización activa.
  - `backend/apps/inbox/models.py`, `views.py`, `urls.py`, `serializers.py`, `services.py`, `sse.py`, `tests.py`: `OrgScopedManager`, ViewSets migrados, `InboxAttachmentView` (`/api/inbox/adjuntos/<mensaje_id>/`) con control por organización y firmas temporales, `ConversationSerializer.contacto_id_ref` validado por org, `enviar_mensaje_flujo`/`derivar_conversacion` con filtro `organizacion_id` y verificación de org activa, y SSE bloqueando orgs suspendidas (`403`) y verificando `envelope["organizacion_id"]` en `_event_visible_to_user`.
  - `backend/apps/campaigns/models.py`, `views.py`, `serializers.py`, `services.py`: `OrgScopedManager`, ViewSets/APIViews migrados, `SequenceStepSerializer`/`SequenceSerializer` validan pertenencia de `plantilla`, y `procesar_lote`/`procesar_secuencias`/`lanzar_programadas` excluyen organizaciones suspendidas.
  - `backend/apps/social/models.py`, `views.py`, `services.py`: `OrgScopedManager`, ViewSets migrados y `aplicar_reglas`/`publicar_post`/`publicar_vencidas` excluyen organizaciones suspendidas.
  - `backend/apps/importacion/views.py`: migrado a `OrgScopedAPIView`.
  - `backend/openapi/crm.json` y `frontend/src/types/crm.api.ts`: regenerados tras añadir `/api/inbox/adjuntos/{mensaje_id}/`.
- **Decisiones tomadas:**
  - **Migración segura de `MetaWebhookView`:** se exige `webhook_token` por defecto en `GET` y `POST` (devolviendo `404` sin crear logs huérfanos). Como puente de migración para instalaciones existentes de una sola organización, se añadió `META_WEBHOOK_ALLOW_LEGACY_SINGLE_ORG=true` (solo activo mientras `Organization.objects.count() <= 1`), la migración de datos `channels/0004` y el comando `migrar_webhooks_meta`.
  - **Adjuntos privados de inbox/correo compatibles con el navegador:** `MessageSerializer.archivo_url` y los adjuntos de correo apuntan ahora a `/api/inbox/adjuntos/<mensaje_id>/?sig=<token>` (firmado con `TimestampSigner` ligado a `mensaje_id` + `organizacion_id`, vigencia de 1 h), manteniendo compatibilidad con `<img src>` en el frontend mientras cualquier petición autenticada de otra organización recibe `404` y el acceso directo a `/media/.../inbox/attachments/...` queda bloqueado (`403` en `DEBUG`).
  - **Exclusión de `core:respaldo:ver` en roles de organización:** se mantiene en `PERMISOS_CATALOGO` (para `es_admin_plataforma` y compatibilidad con `bun run check:permisos`), pero se retiró de `ROLES_BASE["Administrador"]`, se ocultó a no-plataforma en `PermissionCatalogView` y se bloqueó en `RoleSerializer`, `User.has_perm_code` y `BackupStatusView`.
- **Pruebas ejecutadas y resultado:**
  - `cd backend && uv run python manage.py makemigrations --check --dry-run`: **No changes detected** (código `0`).
  - `cd backend && uv run python manage.py check`: **System check identified no issues (0 silenced)** (código `0`).
  - `cd backend && uv run ruff check apps config`: **All checks passed!** (código `0`).
  - `cd backend && uv run python manage.py spectacular --file openapi/crm.json`: **0 errors** (código `0`).
  - `cd frontend && bun run tipos:crm`: regenerado `src/types/crm.api.ts` (código `0`).
  - `cd frontend && bun run check:permisos`: **OK (52 códigos frontend verificados contra 55 backend)** (código `0`).
  - `cd frontend && bun run typecheck`: **0 errors** (código `0`).
  - `cd frontend && bun run lint`: **0 errors, 15 warnings preexistentes** (código `0`).
  - `cd backend && uv run python -m pytest`: **130 passed in 73.06s** (115 existentes + 15 nuevas de aislamiento multi-org, código `0`).
- **Pendiente para siguientes fases:**
  - **Fase 3:** resolver `PublicBrandingView` por `Host`/`OrganizationDomain` con respaldo por `slug` (devolviendo `404` si no existe o está suspendida), incluir/validar `org_id` en los tokens JWT y SSE, y cargar la marca en login/layout del frontend.
  - **Fase 4 y 5:** API `/api/plataforma/` y permisos `plataforma:organizacion:ver` / `plataforma:organizacion:gestionar`, modo "entrar como", comando `crear_organizacion` e interfaz `/plataforma`.
  - **Fase 6:** añadir `--organizacion` a `seed_permisos`, `seed_crm_base` y `seed_demo` (filtrando `User` por organización en `--reset`), documentar despliegue multi-dominio y vigilar el índice HNSW de `pgvector` si crece la densidad de organizaciones.

---

## Registro de la fase 3

- **Archivos creados:**
  - `backend/apps/core/test_login_por_organizacion.py`: 8 pruebas de resolución de marca por Host, respaldo por slug, claim `org_id` en login y refresh, y rechazo de JWT con `org_id` ajeno o ausente.
  - `frontend/src/lib/marca.ts`: hook `useMarcaPublica` (TanStack Query, clave `["core", "marca-publica"]`) que consume `/api/core/branding/`.
- **Archivos modificados:**
  - `backend/apps/core/authentication.py`: `emitir_refresh_token(user)` añade `org_id` al refresh (el access lo hereda). `OrganizationJWTAuthentication` responde 401 si `token.org_id != user.organizacion_id`, antes de comprobar la suspensión.
  - `backend/apps/core/views.py`: `PublicBrandingView` resuelve la organización con `_resolver_organizacion_publica`: primero `OrganizationDomain` por `request.get_host()` (sin puerto); si el host no tiene dominio, `?slug=` como respaldo; si no hay coincidencia, 404. Se eliminó la creación implícita de `Organization` en esa vista. `LoginView` y `RefreshTokenView` usan `emitir_refresh_token`; el refresh devuelve 401 si el token viejo no trae el `org_id` de la organización del usuario.
  - `backend/apps/core/tests.py`: el test de branding envía `HTTP_HOST="localhost"` (el dominio por defecto de `seed_permisos`).
  - `backend/apps/core/test_multiorg_isolation.py`, `backend/apps/inbox/tests.py`: los JWT de prueba se emiten con `emitir_refresh_token`.
  - `backend/openapi/crm.json`: regenerado (nuevo parámetro `slug` en `/api/core/branding/`).
  - `frontend/src/types/crm.api.ts`: regenerado con `bun run tipos:crm`.
  - `frontend/src/components/providers/AppProviders.tsx`: sustituido el `useEffect` silencioso por `SincronizarMarca`, que guarda la marca en el store y, si falla, la borra y llama a `notifyError` (`utils/notify.ts`, mensaje vía `utils/apiError.ts`).
  - `frontend/src/app/login/page.tsx`: `Skeleton` mientras carga la marca y sin marca previa.
  - `frontend/src/components/layout/DashboardShell.tsx`: `Skeleton` en la cabecera del menú mientras carga la marca.
  - `frontend/src/store/useAuthStore.ts`: `setBranding` acepta `null`.
  - `docs/PLAN_MULTI_ORGANIZACION.md`: esta sección.
- **Decisiones tomadas:**
  - El host se toma de `request.get_host()`, con lo que `ALLOWED_HOSTS` sigue aplicando. El slug es solo respaldo y nunca anula un dominio registrado.
  - Una organización suspendida sigue resolviendo su marca (200). Así el login puede mostrar el mensaje de suspensión; el bloqueo real sigue en login, refresh y JWT.
  - El claim `org_id` es `null` para el administrador de plataforma (D2). Un token sin claim de un usuario de organización se rechaza con 401; los usuarios deben volver a iniciar sesión tras desplegar.
  - Se usa `Skeleton` y `notifyError` en lugar de estados nuevos en el store: el estado de carga vive en la query.
- **Pruebas ejecutadas y resultado:**
  - `cd backend && uv run python -m pytest`: **138 passed in 78.37s** (130 previas + 8 nuevas).
  - `cd backend && uv run python manage.py spectacular --file openapi/crm.json`: 0 errores; las 7 advertencias son las de enums y operationId ya existentes.
  - `cd backend && uv run python manage.py makemigrations --check --dry-run`: No changes detected.
  - `cd backend && uv run ruff check apps config`: All checks passed.
  - `cd frontend && bun run tipos:crm`: regenerado correctamente.
  - `cd frontend && bun run typecheck`: sin errores (`tsc --noEmit`).
  - `cd frontend && bun run lint`: 0 errores, 15 advertencias preexistentes.
  - `check:permisos` no se ejecutó: esta fase no toca permisos.
- **Pendiente:**
  - Despliegue con varios dominios: el navegador llama a `API_BASE_URL`, y el backend resuelve la organización por el `Host` que recibe. Si la API vive en otro host que el de la organización, el proxy inverso debe reenviar el `Host` original (o hay que configurar `USE_X_FORWARDED_HOST` con un proxy de confianza). Esto no está verificado en este repositorio.
  - El frontend no envía `?slug=`; el respaldo por slug queda disponible solo en la API.
  - Verificación visual en navegador de login y layout pendiente (solo se comprobaron typecheck y lint).

---

## Registro de la fase 4

- **Archivos creados:**
  - `backend/apps/core/org_bootstrap.py`: `sembrar_permisos`, `sembrar_roles(org)`, `sembrar_areas(org)`, extraídos de `seed_permisos` para reutilizarlos.
  - `backend/apps/crm/bootstrap.py`: `sembrar_tablero_base(org)` (tablero predeterminado, etapas y tipos de actividad), extraído de `seed_crm_base`.
  - `backend/apps/core/platform_services.py`: `crear_organizacion` (una `transaction.atomic`), `metricas_organizacion`, `primer_administrador`, `emitir_token_soporte`.
  - `backend/apps/core/platform_serializers.py`, `platform_views.py`, `platform_urls.py`: API `/api/plataforma/organizaciones/`.
  - `backend/apps/core/management/commands/crear_organizacion.py`.
  - `backend/apps/core/test_plataforma_api.py`: 27 casos de prueba (parametrizados).
- **Archivos modificados:**
  - `permissions_catalog.py`: permisos `plataforma:organizacion:ver` y `plataforma:organizacion:gestionar`, más `AREAS_BASE`.
  - `permissions.py`: `PlatformAdminConTOTP` (administrador de plataforma con TOTP confirmado).
  - `views.py`: `TwoFADisableView` responde 403 al administrador de plataforma.
  - `seed_permisos.py` y `seed_crm_base.py`: usan los helpers (sin cambio de comportamiento).
  - `config/urls.py` (ruta `api/plataforma/`), `config/settings.py` (`PLATAFORMA_ENTRAR_COMO_MINUTOS`, 15 por defecto).
  - `backend/openapi/crm.json` y `frontend/src/types/crm.api.ts`, regenerados.
- **Endpoints:** `GET/POST organizaciones/`, `GET/PATCH/PUT organizaciones/{id}/` (sin DELETE: 405), `POST {id}/suspender|reactivar/`, `GET {id}/metricas/`, `GET/POST {id}/dominios/`, `PATCH/DELETE {id}/dominios/{dominio_id}/`, `POST {id}/entrar-como/`. Cada escritura queda en `registrar_evento_seguridad` (`PLATAFORMA_ORG_CREADA`, `_EDITADA`, `_SUSPENDIDA`, `_REACTIVADA`, `PLATAFORMA_DOMINIO_*`, `PLATAFORMA_ENTRAR_COMO`).
- **Decisiones:**
  - Permisos: ver para lecturas, gestionar para escrituras (`permission_code_map`). Solo `es_admin_plataforma` los tiene (`is_platform_only_permission` ya cubre el prefijo `plataforma:`; el rol Administrador los excluye).
  - TOTP obligatorio: el login del administrador de plataforma sin dispositivo funciona (necesita llegar a `/auth/2fa/setup`), pero todo `/api/plataforma/` responde 403 hasta confirmar el TOTP. Si tiene TOTP, el login ya exige el código. No puede desactivarlo.
  - "Entrar como": el administrador de plataforma no tiene organización, así que el token se emite para un usuario real de la organización (por defecto su primer administrador, o `usuario_id`), con `org_id` forzado, claim `soporte_por`, 15 min y sin refresh. No se permite en organizaciones suspendidas.
  - Alta: el estado de la organización solo cambia con suspender/reactivar (`estado` es de solo lectura en PATCH). El correo duplicado se rechaza (D4). La contraseña temporal se devuelve una sola vez y se valida con `validate_password`.
  - El administrador inicial lleva rol Administrador e `is_superuser=True` (igual que `seed_admin`), y todas las áreas por defecto.
- **Pruebas:**
  - `uv run python -m pytest apps/core/test_plataforma_api.py`: 27 passed. Incluye 403 de un administrador de organización en los 12 endpoints, 403 sin 2FA, atomicidad del alta (rollback si falla el tablero), token de soporte y auditoría.
  - `uv run python -m pytest` completo: **165 passed** en 87 s (138 + 27).
  - `ruff check apps config`: OK. `makemigrations --check`: sin cambios. `spectacular`: 0 errores.
  - `bun run tipos:crm`: OK. `bun run check:permisos`: OK (52 frontend / 57 backend). No toqué el frontend, así que no ejecuté `typecheck` ni `lint`.
- **Pendiente:**
  - No hay campo "cambiar contraseña al primer inicio": la contraseña temporal no se fuerza a cambiar (requeriría un campo nuevo y migración, y el flujo en la fase 5).
  - Las acciones hechas con el token de soporte aparecen como del usuario destino; solo el evento `PLATAFORMA_ENTRAR_COMO` y el claim `soporte_por` las distinguen.
  - La interfaz `/plataforma` y el alta de TOTP del administrador de plataforma en el frontend son de la fase 5. No hay endpoint para editar el administrador inicial ni listar usuarios por organización.

---

## Registro de la fase 5

- **Archivos creados (frontend):**
  - `frontend/src/features/plataforma/api.ts`: llamadas a `/api/plataforma/organizaciones/` con los tipos de `crm.api.ts` (listado, detalle, alta, suspender/reactivar, métricas, dominios, entrar como) y claves de TanStack Query `PLATAFORMA_KEYS`.
  - `frontend/src/features/plataforma/sesionSoporte.ts`: `iniciarSoporte` y `salirSoporte` (cambian el token y vacían la caché de consultas).
  - `frontend/src/features/plataforma/components/`: `PlataformaGuard.tsx`, `OrganizacionesView.tsx` (lista), `NuevaOrganizacionDialog.tsx` (alta; muestra la contraseña temporal una sola vez), `OrganizacionDetalleView.tsx` (datos, uso, consumo de IA, dominios, suspender/reactivar, entrar como), `SoporteBanner.tsx` (aviso con salida y caducidad automática), `ConfirmDialog.tsx`.
  - `frontend/src/app/(dashboard)/plataforma/page.tsx` y `plataforma/[id]/page.tsx`.
- **Archivos modificados (frontend):**
  - `frontend/src/utils/permisos.ts`: bloque `plataforma.organizacion` (ver, gestionar) y `esAdminPlataforma(permisos)`.
  - `frontend/src/store/useAuthStore.ts`: `sesionSoporte` (persistido), `iniciarModoSoporte` y `salirModoSoporte`. `clearSession` también lo limpia.
  - `frontend/src/components/layout/DashboardShell.tsx`: grupo de menú «Plataforma» visible solo con `esAdminPlataforma`, y `SoporteBanner` encima del contenido.
- **Sin cambios:** backend, `openapi/crm.json` y `crm.api.ts` (el contrato de la fase 4 bastó; no hizo falta regenerar).
- **Decisiones:**
  - Visibilidad de `/plataforma` por `permisos.includes("plataforma:organizacion:ver")`, no por `hasPermission`: este devuelve `true` a cualquier superusuario de organización. El backend ya solo concede los permisos `plataforma:*` al administrador de plataforma (D2).
  - «Entrar como»: se guardan los tokens y el usuario del administrador en el store, se usa el token de soporte (sin refresh) y se muestra el aviso. Salir restaura la sesión del administrador. Al caducar el token (`expira_en`) se sale solo.
  - Al entrar o salir se vacía la caché de TanStack Query para que no mezcle datos de la organización con los de la plataforma.
  - Suspender, reactivar y entrar como piden confirmación. «Entrar como» queda en la auditoría en el servidor.
  - Los totales de usuarios vienen de `metricas`. No hay listado de usuarios por organización porque la API no lo tiene (ver pendiente).
  - Sin textos de caducidad ni límites hardcodeados: la duración la fija `PLATAFORMA_ENTRAR_COMO_MINUTOS` y el aviso muestra la fecha que devuelve la API.
- **Pruebas ejecutadas:**
  - `cd frontend && bun run typecheck`: sin errores (`tsc --noEmit`, exit 0).
  - `cd frontend && bun run lint`: 0 errores, 15 advertencias. Las 15 ya existían en otros archivos; ninguna en los archivos de esta fase.
  - `cd frontend && bun run check:permisos`: «Sincronización de permisos OK: 54 códigos del frontend verificados contra 57 del backend.»
  - `cd frontend && bun run build`: exit 0. Genera `/plataforma` y `/plataforma/[id]`.
  - No se ejecutó `uv run python -m pytest`: esta fase no toca el backend.
  - No se probó en navegador (no hay stack levantado): el flujo de alta, suspensión y entrar como solo está verificado por tipos, lint y build.
- **Pendiente:**
  - Listado de usuarios por organización: la API de plataforma no lo tiene. Solo se muestran totales.
  - Edición de los datos de la organización (PATCH): el frontend no tiene formulario de edición; la API sí.
  - La lista carga solo la primera página (50 organizaciones). Falta paginación.
  - Alta de TOTP del administrador de plataforma: el frontend no lo guía. Sin TOTP confirmado, `/api/plataforma/` responde 403 y la sección muestra el mensaje de error; el administrador tiene que usar «Mi Seguridad y 2FA».
  - Las acciones hechas en modo soporte aparecen como del usuario destino en la interfaz; solo la auditoría las distingue.
  - Verificación visual en navegador pendiente.

---

## Registro de la fase 6

- **Archivos creados:** `backend/apps/core/test_fase6.py` (9 pruebas), `backend/apps/core/migrations/0006_user_debe_cambiar_password.py`, `docs/MULTI_ORGANIZACION_OPERACION.md` (alta de organización, proxy inverso, `ALLOWED_HOSTS`, CORS, 2FA de plataforma).
- **Archivos modificados:**
  - `backend/apps/core/test_multiorg_isolation.py`: la prueba única de CRUD cruzado pasó a `test_org_b_no_lee_edita_ni_borra_objetos_de_a`, parametrizada con 37 endpoints de detalle (GET/PATCH/DELETE de Org B → 404 y el propietario sí lo ve). Nuevas: listados de B sin objetos de A, todas las `@action` de detalle descubiertas en el resolvedor de URLs (404/405, nunca 200/400/403/500) y una prueba de cobertura que falla si aparece un ViewSet con detalle por `pk` que no esté en la tabla (`OBJETIVOS`) ni exento.
  - `backend/apps/core/models.py`, `serializers.py` (`MeSerializer`, solo lectura), `views.py` (`ChangePasswordView` apaga la bandera), `platform_services.py` (el administrador del alta nace con `debe_cambiar_password=True`), `authentication.py` (mientras la bandera esté activa, 403 salvo `auth/me`, `auth/change-password` y `auth/logout`; el token de soporte «entrar como» queda exento).
  - `backend/apps/core/management/commands/seed_demo.py`: `--organizacion` (slug o ID); `--reset` filtra los usuarios por organización; los correos demo de una organización indicada usan `@<slug>.example.org` (correo único global). `seed_admin` ya tenía `--organizacion` desde la fase 2.
  - `backend/config/settings.py` y `.env.example`: `DJANGO_USE_X_FORWARDED_HOST` (apagado por defecto).
  - `backend/conftest.py`: fixture autouse que vacía `DatabaseCache` (los contadores de throttle se acumulaban entre pruebas y daban 429).
  - `backend/apps/core/test_multiorg_models.py`: la prueba de migración restauraba solo hasta `0004`; ahora migra a la hoja de `core` (dejaba el esquema sin la columna nueva para las pruebas siguientes).
  - Frontend: `login/page.tsx` (aviso y redirección a `/seguridad` si `debe_cambiar_password`), `(dashboard)/seguridad/page.tsx` (alerta), `features/plataforma/components/PlataformaGuard.tsx` (aviso y botón «Activar 2FA» hacia `/seguridad` si el administrador de plataforma no tiene 2FA). `backend/openapi/crm.json` y `frontend/src/types/crm.api.ts` regenerados.
- **Decisiones:** la contraseña temporal se fuerza en el servidor (autenticación), no solo en la interfaz. El usuario no puede apagar la bandera por la API (solo lectura; hay prueba). Sin 2FA el administrador de plataforma puede iniciar sesión solo para llegar a `/seguridad`.
- **Fugas reales halladas:** ninguna. La prueba parametrizada, la de acciones de detalle y las de webhooks (token y firma de A con payload hacia el número de B, y webchat) no mostraron cruces.
- **2FA (punto 2):** `PlatformAdminConTOTP` solo comprueba que haya dispositivo, pero el login ya exige el código: sin código → `{"requires_2fa": true}` sin tokens; código malo → 401 y `throttling_failure_count` sube (django-otp frena la fuerza bruta); código bueno → acceso a `/api/plataforma/`. Prueba: `test_login_de_admin_de_plataforma_exige_segundo_factor`. Riesgo residual documentado: quien tenga la contraseña de un administrador de plataforma que aún no activó 2FA puede registrar su propio dispositivo.
- **Pruebas ejecutadas:**
  - `cd backend && uv run python -m pytest`: **213 passed** en 124 s. Un intento previo dio 16 fallos y 2 errores (429 por caché y esquema desfasado); causas corregidas arriba, no ocultadas.
  - `ruff check apps config`: All checks passed. `makemigrations --check`: No changes detected. `spectacular`: 0 errores.
  - `bun run tipos:crm`: OK. `bun run check:permisos`: OK (54 frontend / 57 backend). `bun run typecheck`: sin errores. `bun run lint`: 0 errores, 15 advertencias preexistentes. `bun run build`: exit 0.
- **Pendiente:** el flujo de contraseña temporal y el aviso de 2FA solo están verificados por pruebas de API, tipos, lint y build, no en navegador. Con la bandera activa el resto del panel muestra 403 hasta que se cambie la contraseña (no hay redirección global en `DashboardShell`). Las pruebas de SSE, caché, RAG y suspensión ya existían de la fase 2 y no se duplicaron. El proxy inverso real sigue sin verificarse (no está en el repositorio).
