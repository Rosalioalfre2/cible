# Cible

**Cible** es un CRM de código abierto para organizaciones que atienden a su comunidad por mensajería: una sola bandeja para WhatsApp, Instagram, Facebook Messenger, Telegram, correo y chat web, con seguimiento de casos, campañas, flujos automáticos e inteligencia artificial configurable.

![Licencia: AGPL-3.0](https://img.shields.io/badge/licencia-AGPL--3.0-blue)
![Estado: alfa](https://img.shields.io/badge/estado-alfa-orange)

![Bandeja omnicanal de Cible con una conversación abierta y la ficha del contacto](docs/capturas/bandeja.png)

También hay tema claro: [ver la bandeja en tema claro](docs/capturas/bandeja-clara.png).

> **Estado: alfa.** Cible funciona de punta a punta en pruebas, pero aún no se ha usado en producción. Lee la sección [Limitaciones y riesgos](#limitaciones-y-riesgos) antes de conectarlo a cuentas reales.

## Qué incluye

| Área | Contenido |
|---|---|
| **Bandeja omnicanal** | Tres columnas con tiempo real (SSE sobre PostgreSQL `LISTEN/NOTIFY`), filtros por canal y estado, respuestas rápidas, notas internas con @menciones, asignación automática, SLA y pausa del bot |
| **Canales** | WhatsApp Cloud API, WhatsApp por QR (Evolution API), Instagram, Facebook Messenger, Telegram, correo (IMAP/SMTP, Gmail, Microsoft Graph) y chat web |
| **Contactos 360°** | Fichas, organizaciones aliadas, etiquetas, campos dinámicos, importación y exportación, Habeas Data (consentimientos y solicitudes de acceso o eliminación) |
| **Seguimiento** | Tablero Kanban, lista y calendario, historial por caso y actividades con semáforo |
| **Campañas** | Plantillas de Meta, envío con límite de ritmo, secuencias programadas y respeto a las bajas |
| **Flujos** | Constructor visual de conversaciones (menús, condiciones, captura de datos, derivación) con simulador y versionado |
| **IA configurable** | Proveedores Anthropic, OpenAI, Google Gemini y APIs compatibles, rutas por función con respaldo, topes de gasto, base de conocimiento (RAG con pgvector) y reportes semanales |
| **Redes sociales** | Moderación de comentarios de Facebook e Instagram y calendario de publicaciones |
| **Reportes** | SLA, tiempos de respuesta y satisfacción (CSAT) |
| **Seguridad y operación** | Roles y permisos, inicio de sesión con Google (OAuth 2.0 / OIDC), 2FA (TOTP), auditoría, credenciales cifradas, webhooks verificados, respaldo y restauración de PostgreSQL |

## Capturas

| | |
|---|---|
| **Tablero de seguimiento**<br>![Tablero Kanban de casos](docs/capturas/seguimiento.png) | **Contactos 360°**<br>![Directorio de contactos](docs/capturas/contactos.png) |
| **Flujos automáticos**<br>![Constructor visual de flujos](docs/capturas/flujos.png) | **Reportes**<br>![Gráficas de SLA y satisfacción](docs/capturas/reportes.png) |
| **Centro de IA**<br>![Rutas de IA por función](docs/capturas/centro-ia.png) | **Canales**<br>![Configuración de canales](docs/capturas/canales.png) |
| **Campañas**<br>![Listado de campañas](docs/capturas/campanas.png) | |

*Capturas con datos de demostración ficticios.*

## Arquitectura

Cuatro contenedores y una sola base de datos, sin Redis ni almacenamiento externo:

- **`postgres`**: PostgreSQL 16 con pgvector. Guarda los datos, las colas (Procrastinate), la caché y los embeddings.
- **`evolution`**: Evolution API v2 para WhatsApp por QR.
- **`backend`**: Django 6 + Django REST Framework + Procrastinate, servido con uvicorn. El worker de colas corre dentro de este contenedor.
- **`frontend`**: Next.js 16, React 19 y MUI.

El contrato entre ambos lados es OpenAPI: el backend lo genera (`backend/openapi/crm.json`) y el frontend deriva sus tipos de él.

## Inicio rápido

Requisitos: Docker con Compose v2 y `openssl`.

```bash
git clone https://github.com/Rosalioalfre2/cible.git
cd cible
./scripts/generar-env.sh     # crea .env con secretos aleatorios
docker compose up --build
```

Al primer arranque se aplican las migraciones, se siembran los permisos y los catálogos y se crea el usuario administrador. **La contraseña inicial se genera al azar y aparece una sola vez en los logs del backend**:

```bash
docker compose logs backend | grep "Contraseña generada"
```

Luego abre <http://localhost:3000> con el correo `admin@example.org` (se cambia con `INITIAL_ADMIN_EMAIL` en `.env`).

En desarrollo (sin `COMPOSE_FILE` en `.env`) el backend también carga datos de demostración ficticios: contactos, conversaciones, casos, campañas y un flujo de ejemplo. Los usuarios demo son `demo.*@example.org`. Los datos de demostración nunca se cargan en producción.

Para varias organizaciones en una misma instalación (usuarios, roles y un ejemplo con dos organizaciones) ver [`docs/MULTI_ORGANIZACION_OPERACION.md`](docs/MULTI_ORGANIZACION_OPERACION.md).

| Servicio | URL |
|---|---|
| Frontend | <http://localhost:3000> |
| API | <http://localhost:8000> |
| Evolution API | <http://localhost:8085> |

## Despliegue en producción

Las imágenes se publican en GitHub Container Registry con cada versión, así que desplegar es descargar, no compilar:

```bash
./scripts/generar-env.sh
# En .env: APP_ENV=production, OUTBOUND_MODE=live si quieres enviar de verdad,
# NEXT_PUBLIC_API_URL=https://api.tu-dominio.org y CIBLE_VERSION=v0.1.0
docker compose -f docker-compose.yml pull
docker compose -f docker-compose.yml up -d
```

- Fija siempre `CIBLE_VERSION` a una versión concreta; evita `latest`.
- Pon el sistema detrás de HTTPS (un proxy inverso como Caddy o Nginx).
- Programa respaldos y prueba la restauración: ver [infra/backup/README.md](infra/backup/README.md).
- En producción no se cargan los datos de demostración.

## Autenticación con Google (opcional)

Cible admite inicio de sesión con Google (OAuth 2.0 / OIDC con PKCE `S256`, `state` de un solo uso y verificación RS256 de `id_token` y `nonce`), configurado a nivel de despliegue:

1. En **Google Cloud Console → APIs y servicios → Credenciales**, crea un ID de cliente OAuth 2.0 (Aplicación web).
2. Registra en **URI de redireccionamiento autorizados** la ruta `/login/google/callback` de cada dominio de frontend (por ejemplo, `http://localhost:3000/login/google/callback` en desarrollo o `https://crm.tu-org.org/login/google/callback` en producción). Cada origen debe estar en `DJANGO_CORS_ALLOWED_ORIGINS`.
3. Define `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET` en `.env` (opcionalmente `GOOGLE_REDIRECT_URI` para forzar una URI fija) y reinicia el backend.

Comportamiento de seguridad:
- El botón **Continuar con Google** solo aparece en `/login` cuando `GOOGLE_CLIENT_ID` y `GOOGLE_CLIENT_SECRET` están configurados (`GET /api/core/auth/providers/`).
- Solo pueden entrar **usuarios ya registrados y activos** en Cible (emparejados por cuenta Google vinculada o correo verificado de Google); no hay auto-registro abierto.
- Si el usuario tiene **2FA (TOTP)** activo en Cible, tras validar Google se solicita igualmente el código de 6 dígitos antes de emitir tokens.
- Desde **Mi Seguridad** (`/seguridad`) cada usuario puede vincular o desvincular su cuenta de Google (siempre que mantenga una contraseña activa). Todos los eventos se registran en la bitácora de auditoría.

## Chat web embebible (WebChat)

Un canal de tipo `webchat` expone dos endpoints públicos (sin autenticación, límite de 60 peticiones/min):

- `POST /api/channels/webhooks/webchat/<token>/mensaje/` con `session_id`, `nombre` y `contenido` (máx. 4000 caracteres).
- `GET /api/channels/webhooks/webchat/<token>/mensajes/?session_id=...` devuelve los últimos 100 mensajes de la sesión.

`session_id` identifica al visitante y se guarda como `contacto_external_id` de la conversación. Las respuestas de agentes o del bot se leen con el `GET`: no hay envío a servicios externos.

**Instalar:** en Canales, el botón **Instalar en mi sitio** de la tarjeta del canal abre una guía paso a paso: abrir un chat de prueba (`/webchat-test.html` con el token ya cargado), copiar el código y pegarlo antes de `</body>` del sitio (en WordPress: plugin "WPCode" o "Insert Headers and Footers", o `footer.php`). El código es:

```html
<script src="https://TU_FRONTEND/webchat-widget.js" data-api="https://TU_API" data-token="TOKEN" data-title="Chat" data-color="#1976d2" async></script>
```

Requisitos para un sitio real:

1. El dominio del sitio debe estar en `DJANGO_CORS_ALLOWED_ORIGINS`.
2. Frontend y API deben ser públicos y, si el sitio usa HTTPS, también ellos.
3. `webchat-widget.js` se sirve desde `frontend/public`; el frontend debe estar desplegado o el archivo alojado en otro hosting estático.

## Modo seguro de envíos

La variable `OUTBOUND_MODE` controla si Cible envía mensajes reales:

- `captura` (predeterminado en desarrollo): no sale nada hacia fuera. Los envíos se guardan y se ven en Configuración → Canales → Capturas de envío.
- `live`: envía de verdad por los canales conectados. Úsalo solo cuando quieras que el sistema hable con personas reales.

Para vincular un WhatsApp real por QR hace falta `OUTBOUND_MODE=live`: en `captura` el QR que se muestra es de prueba.

## Desarrollo

```bash
# Backend
cd backend
uv sync
uv run python -m pytest
uv run ruff check .
uv run python manage.py spectacular --file openapi/crm.json

# Frontend
cd frontend
bun install
bun run tipos:crm
bun run typecheck
bun run lint
bun run check:permisos
bun run build
```

Reglas del proyecto en [CONTRIBUTING.md](CONTRIBUTING.md): permisos con formato `modulo:entidad:accion`, catálogos en la base de datos y no en el código, fechas `dd/mm/yyyy` en la interfaz, y contratos OpenAPI sincronizados.

## Limitaciones y riesgos

- **WhatsApp por QR no es la API oficial de Meta.** Evolution usa una conexión no oficial y WhatsApp puede bloquear el número. Para producción usa WhatsApp Cloud API. Si pruebas por QR, usa un número secundario.
- **Datos personales.** Cible trata contactos y mensajes de personas. Quien lo despliega es responsable de cumplir la ley de protección de datos de su país y de configurar respaldos y accesos.
- **Probado sobre todo con simulaciones.** El correo, Telegram, Gmail, Microsoft Graph y Meta Cloud se probaron con servidores simulados. Se necesitan pruebas con cuentas reales.
- **Importador de datos.** El formato de columnas es un supuesto y debe validarse con una exportación real.
- **Sin garantías.** Es software libre bajo AGPL-3.0, sin garantía de ningún tipo.

## Contribuir

Las contribuciones son bienvenidas. Empieza por [CONTRIBUTING.md](CONTRIBUTING.md). Para reportar una vulnerabilidad, **no abras un issue público**: sigue [SECURITY.md](SECURITY.md).

## Licencia

Cible se distribuye bajo la licencia [GNU Affero General Public License v3.0](LICENSE). Si ofreces Cible modificado como servicio en red, debes poner a disposición de sus usuarios el código fuente de tus modificaciones.

Evolution API es un proyecto independiente con su propia licencia; Cible lo usa como servicio externo. Las dependencias de terceros conservan sus licencias respectivas.
