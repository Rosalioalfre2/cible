# Registro de cambios

Todos los cambios relevantes de Cible se documentan aquí. El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y el proyecto usa [versionado semántico](https://semver.org/lang/es/).

## [Sin publicar]

### Agregado
- Autenticación con Google (OAuth 2.0 / OIDC con PKCE `S256`, `state` de un solo uso y validación RS256 de `id_token` + `nonce`) configurable por despliegue (`GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`), acceso restringido a usuarios existentes, soporte obligatorio de 2FA (TOTP) cuando está activo, vinculación/desvinculación desde `/seguridad` y registro en auditoría.

## [0.1.0] - 2026-12-04

Primera versión alfa.

### Agregado
- Bandeja omnicanal con tiempo real (SSE sobre PostgreSQL `LISTEN/NOTIFY`), filtros por canal, respuestas rápidas, notas internas, asignación automática y SLA.
- Canales: WhatsApp Cloud API, WhatsApp por QR (Evolution API), Instagram, Facebook Messenger, Telegram, correo (IMAP/SMTP, Gmail, Microsoft Graph) y chat web.
- Contactos 360°, organizaciones aliadas, etiquetas, campos dinámicos, Habeas Data (consentimientos y solicitudes).
- Tablero de seguimiento (Kanban, lista y calendario), chatter y actividades.
- Campañas con límite de ritmo, plantillas de Meta, secuencias, reportes de SLA, tiempos y satisfacción (CSAT).
- Flujos de conversación visuales con simulador y versionado.
- Centro de IA configurable (Anthropic, OpenAI, Google Gemini y APIs compatibles), base de conocimiento con pgvector y reportes semanales.
- WebChat embebible: burbuja para instalar en cualquier sitio, con guía "Instalar en mi sitio" en la tarjeta del canal y página de prueba.
- Migración desde otros CRM: importación de contactos, embudos y reglas desde CSV/Excel (permiso `migracion:crm:importar`).
- Moderación de comentarios de Facebook e Instagram y calendario de publicaciones.
- Roles y permisos, 2FA, auditoría, credenciales cifradas, respaldo y restauración de PostgreSQL.
- Imágenes de Docker publicadas en GitHub Container Registry (`ghcr.io`) para backend, frontend y PostgreSQL.
- La URL de la API del frontend se lee al arrancar el contenedor (`CIBLE_API_URL`), no al compilar.

### Seguridad
- Los secretos ya no tienen valores por defecto: `scripts/generar-env.sh` los genera aleatorios.
- La contraseña del administrador inicial se genera al azar y se muestra una sola vez.
- En producción, el backend se niega a arrancar con una clave secreta débil o de ejemplo.
- Evolution API queda fijada a la versión `v2.3.8`.
