# Manual técnico · Instalación de Cible para FUNAVID

Para una persona técnica que tenga que instalar, mantener o recuperar el sistema. Complementa al [README](../README.md) y al [runbook de respaldos](../infra/backup/README.md).

## 1. Qué se necesita

- Un servidor Linux (VPS) con al menos 2 vCPU, 4 GB de RAM y 40 GB de disco, con Docker y Docker Compose v2. Ver [DESPLIEGUE_FUNAVID.md](DESPLIEGUE_FUNAVID.md).
- Un subdominio para la interfaz (por ejemplo `crm.funavid.org`) y otro para la API (`api.crm.funavid.org`), los dos apuntando a la IP del servidor.
- **Cuentas a nombre de FUNAVID:** servidor, dominio, correo y repositorio. La Dirección guarda las contraseñas maestras. Las contraseñas nunca se escriben en este documento ni se envían por chat.

## 2. Instalación desde cero

```bash
git clone https://github.com/Rosalioalfre2/cible.git
cd cible
./scripts/generar-env.sh                 # genera .env con secretos aleatorios
```

Edita `.env`:

```
APP_ENV=production
OUTBOUND_MODE=captura                    # "live" solo cuando la Dirección autorice envíos reales
DJANGO_ALLOWED_HOSTS=api.crm.funavid.org
DJANGO_CORS_ALLOWED_ORIGINS=https://crm.funavid.org,https://funavid.org,https://www.funavid.org
NEXT_PUBLIC_API_URL=https://api.crm.funavid.org
INITIAL_ADMIN_EMAIL=<correo institucional de la Dirección>
CIBLE_VERSION=<versión publicada, p. ej. v0.1.0>
```

Levanta el sistema:

```bash
docker compose -f docker-compose.yml pull     # o "up --build" para compilar desde el código
docker compose -f docker-compose.yml up -d
docker compose logs backend | grep "Contraseña generada"   # contraseña inicial del administrador (aparece una sola vez)
```

## 3. Configuración de FUNAVID (una vez)

```bash
docker compose exec backend python manage.py configurar_funavid
```

Crea los tableros **Donaciones Navidad 2026**, **Convenios y alianzas**, **Proyectos y convocatorias** y **Voluntariado** con sus etapas y tiempos de respuesta (SLA). También crea los campos de verificación de prospectos (NIT, sector, municipio, fuente, fecha y estado de verificación, motivo de descarte, enlace a la evidencia) en contactos y en organizaciones aliadas. Se puede ejecutar varias veces sin duplicar nada. Con `--org <slug>` se aplica a una sola organización.

Después, desde la interfaz:

1. Entra con el administrador, cambia la contraseña y activa 2FA en **Mi Seguridad y 2FA**.
2. Crea los usuarios que nombre la Dirección en **Usuarios** y asígnales un rol en **Roles y Permisos**.
3. Configura el nombre y el logo en **Identidad y Marca**.

## 4. Formulario o chat en funavid.org

1. **Canales** → crea un canal de tipo *Chat web* → **Instalar en mi sitio**.
2. Copia el código `<script …>` y pégalo en WordPress con el plugin *WPCode* (sección pie de página). No cambies el diseño del sitio.
3. Asegúrate de que `https://funavid.org` esté en `DJANGO_CORS_ALLOWED_ORIGINS`.
4. Prueba: escribe un mensaje desde funavid.org y comprueba que llega a la **Bandeja Omnicanal**.

## 5. Respaldo y restauración

- **Automático:** el contenedor `postgres` hace un respaldo diario a las 02:00 (`BACKUP_CRON_SCHEDULE`) y guarda 14 días (`BACKUP_RETENTION_DAYS`). El estado se ve en **Respaldos**.
- **Copia fuera del servidor (obligatoria):** configura `BACKUP_OFFSITE_CMD` (por ejemplo con `rclone` hacia el Google Drive institucional de FUNAVID).
- **Respaldo manual:**
  ```bash
  docker compose exec -T postgres /infra/backup/backup.sh
  ```
- **Restaurar:**
  ```bash
  docker compose stop backend evolution
  docker compose exec -T postgres ls -lh /backups/
  docker compose exec -T postgres /infra/backup/restore.sh \
    --db-dump /backups/db_<fecha>.dump --media-archive /backups/media_<fecha>.tar.gz --yes
  docker compose start evolution backend
  ```
- **Prueba mensual en un contenedor limpio:** `infra/backup/verify_restore_clean_container.sh` (ver el runbook).

## 6. Actualizar a una versión nueva

```bash
docker compose exec -T postgres /infra/backup/backup.sh     # respaldo primero
# cambiar CIBLE_VERSION en .env
docker compose -f docker-compose.yml pull
docker compose -f docker-compose.yml up -d                  # las migraciones se aplican solas al arrancar
```

## 7. Si algo falla

| Síntoma | Revisión |
|---|---|
| La página no abre | `docker compose ps`: los cuatro servicios deben estar en *running*. Reinicia con `docker compose up -d`. |
| Error 500 o "sin servicio" | `docker compose logs --tail 200 backend` |
| Base de datos caída | `docker compose logs postgres`, y revisa el espacio en disco con `df -h`. |
| Disco lleno | Borra imágenes viejas con `docker image prune` y revisa la rotación de `/backups`. |
| Datos dañados | Restaura el último respaldo bueno (sección 5). |
| Usuario bloqueado | El bloqueo dura 15 minutos. Un administrador puede revisar el usuario en **Usuarios**. |

## 8. Pruebas de calidad (para desarrolladores)

```bash
cd backend && uv sync && uv run python -m pytest -q && uv run ruff check .
cd frontend && bun install && bun run typecheck && bun run lint && bun run check:permisos && bun run build
```
