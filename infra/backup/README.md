# Runbook de Respaldo y Restauración (`crm-meta`)

## 1. Arquitectura y alcance

El CRM opera sobre 4 contenedores (`postgres`, `evolution`, `backend`, `frontend`) sin Redis ni S3. Todos los datos críticos residen en:

1. **PostgreSQL 16 + `pgvector`** (`postgres_data`):
   - Esquema `public`: datos del CRM, usuarios, roles, auditoría, contactos, casos, conversaciones, colas `procrastinate`, caché `django_cache` y embeddings vectoriales (`pgvector`).
   - Esquema `evolution`: sesiones e instancias de Evolution API v2 (WhatsApp QR).
2. **Archivos multimedia** (`media_data` → `/app/media` en `backend`):
   - Adjuntos de conversaciones, logos de organización, avatares y documentos RAG.

Los respaldos se almacenan en el volumen Docker `backups` (`/backups`) sin añadir un 5.º contenedor permanente: el servicio `postgres` ejecuta `cron` internamente con el script `/infra/backup/backup.sh`.

## 2. Archivos incluidos

- [backup.sh](infra/backup/backup.sh): `pg_dump` en formato custom (`-Fc -Z 6`), verificación `pg_restore --list`, archivado de `media_data` en `.tar.gz`, checksums `.sha256`, manifiesto `manifest_YYYYMMDD_HHMMSS.json` y rotación automática.
- [restore.sh](infra/backup/restore.sh): validación SHA-256, creación de extensión `vector` y esquema `evolution`, restauración con `pg_restore --clean --if-exists` y extracción de `media_data`.
- [verify_restore_clean_container.sh](infra/backup/verify_restore_clean_container.sh): prueba automatizada en un contenedor limpio `pgvector/pgvector:pg16` (sin compartir volumen de producción).

## 3. Configuración y programación diaria

Variables configurables en `.env` o `docker-compose.yml`:

| Variable | Valor por defecto | Descripción |
| --- | --- | --- |
| `BACKUP_CRON_ENABLED` | `true` | Activa el cron diario dentro del contenedor `postgres`. |
| `BACKUP_CRON_SCHEDULE` | `0 2 * * *` | Horario cron UTC/contenedor (por defecto 02:00 diario). |
| `BACKUP_RETENTION_DAYS` | `14` | Días de retención antes de rotar respaldos antiguos. |
| `BACKUP_KEEP_MIN` | `7` | Mínimo de respaldos recientes que nunca se eliminan. |
| `BACKUP_DIR` | `/backups` | Directorio que lee la API de estado (`GET /api/core/respaldos/`). |
| `BACKUP_OFFSITE_CMD` | `""` | Comando opcional post-respaldo para copia fuera del servidor. |

### Ejecución manual bajo demanda

```bash
docker compose exec -T postgres /infra/backup/backup.sh
```

Para consultar el log del cron dentro del contenedor:

```bash
docker compose exec -T postgres tail -n 100 /backups/cron.log
```

## 4. Copia fuera del servidor (Off-site)

Para cumplir con la regla 3-2-1, configura una sincronización cifrada fuera del servidor (por ejemplo con `rclone` o `rsync` sobre SSH) usando `BACKUP_OFFSITE_CMD` o un timer en el host:

```bash
# Ejemplo con rclone hacia almacenamiento externo cifrado
rclone sync /var/lib/docker/volumes/crm-meta_backups/_data remote:crm-meta-backups --transfers 2
```

## 5. Procedimiento de restauración ante desastres

1. Detener `backend` y `evolution` para evitar escrituras durante la restauración:
   ```bash
   docker compose stop backend evolution
   ```
2. Listar los respaldos disponibles en el volumen:
   ```bash
   docker compose exec -T postgres ls -lh /backups/manifest_*.json /backups/db_*.dump
   ```
3. Ejecutar la restauración seleccionando el `.dump` y su `.tar.gz` correspondiente:
   ```bash
   docker compose exec -T postgres /infra/backup/restore.sh \
     --db-dump /backups/db_crm_comunicacion_YYYYMMDD_HHMMSS.dump \
     --media-archive /backups/media_YYYYMMDD_HHMMSS.tar.gz \
     --yes
   ```
4. Iniciar nuevamente los servicios y validar `/api/core/health/`:
   ```bash
   docker compose start evolution backend
   ```

## 6. Prueba mensual obligatoria en contenedor limpio

Al menos una vez al mes (y tras cambios mayores de esquema), copia o referencia un respaldo reciente desde el volumen `backups` y ejecuta:

```bash
./infra/backup/verify_restore_clean_container.sh /ruta/al/db_crm_comunicacion_YYYYMMDD_HHMMSS.dump /ruta/al/media_YYYYMMDD_HHMMSS.tar.gz
```

El script levanta un contenedor efímero `pgvector/pgvector:pg16`, verifica el SHA-256, restaura la base y los archivos en un directorio temporal, comprueba la extensión `vector`, el esquema `evolution` y las tablas en `public`, y destruye el contenedor temporal al finalizar.
