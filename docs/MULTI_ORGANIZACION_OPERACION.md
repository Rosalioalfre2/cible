# Multi-organización: alta de una organización y despliegue con varios dominios

Una sola base de datos, un backend y un frontend sirven a varias organizaciones (decisiones D1 a D4 de `PLAN_MULTI_ORGANIZACION.md`). El administrador de plataforma (`is_superuser=True`, sin organización) las crea y supervisa.

## 1. Alta de una organización

### Por la interfaz (`/plataforma`)
1. Inicia sesión como administrador de plataforma. Si no tiene 2FA, `/plataforma` muestra un aviso con el botón «Activar 2FA» que lleva a `/seguridad`. Sin TOTP confirmado, toda la API `/api/plataforma/` responde 403.
2. «Nueva organización»: nombre, slug, dominio principal, correo y nombre del primer administrador.
3. La contraseña temporal se muestra **una sola vez**. Entrégala por un canal seguro.
4. El administrador creado queda con `debe_cambiar_password=True`: en su primer inicio de sesión el frontend lo lleva a `/seguridad` y la API rechaza (403) todo salvo `auth/me`, `auth/change-password` y `auth/logout` hasta que cambie la contraseña. El token «entrar como» (soporte) no tiene esa restricción.

El alta es una sola transacción: organización, dominio, roles por defecto, áreas, tablero predeterminado y administrador. Si algo falla no queda nada a medias. El correo del administrador debe ser único en toda la plataforma (D4).

### Por consola
```bash
cd backend
uv run python manage.py crear_organizacion --nombre "Fundación Sol" --slug sol \
  --dominio crm.sol.org --admin-email admin@sol.org --admin-nombre "Ana Sol"
# Administrador de plataforma (sin organización) o de una organización concreta:
uv run python manage.py seed_admin --plataforma --email plataforma@cible.org
uv run python manage.py seed_admin --organizacion sol --email admin2@sol.org
# Datos de demostración en una organización (nunca con APP_ENV=production):
uv run python manage.py seed_demo --organizacion sol
uv run python manage.py seed_demo --organizacion sol --reset   # solo borra lo de esa organización
```
`--organizacion` acepta slug o ID. Los usuarios demo de una organización indicada usan el correo `demo.*@<slug>.example.org` porque el correo es único global.

### Después del alta
- Suspender/reactivar: botón en el detalle de la organización. Una organización suspendida no puede iniciar sesión, refrescar tokens, usar la API, SSE ni webhooks, y las tareas periódicas la omiten.
- Dominios adicionales: pestaña de dominios del detalle (`/api/plataforma/organizaciones/{id}/dominios/`).
- Los canales de Meta deben configurarse con la URL tokenizada `/api/channels/webhooks/meta/<webhook_token>/`.

## 2. Despliegue con varios dominios

La organización se resuelve por el `Host` de la petición a `/api/core/branding/` (modelo `OrganizationDomain`). El slug (`?slug=`) es solo respaldo para desarrollo y nunca anula un dominio registrado.

### Proxy inverso
- **Reenvía el `Host` original** al backend. Si el proxy lo reescribe (por ejemplo al `backend:8000`), el backend no podrá distinguir organizaciones y el login mostrará la marca equivocada o un 404.
  - nginx: `proxy_set_header Host $host;`
  - Caddy: `reverse_proxy backend:8000` conserva el `Host` por defecto.
  - Traefik: conserva el `Host` por defecto (`passHostHeader: true`).
- Si la API vive en un host distinto del dominio de la organización, el navegador llama a `API_BASE_URL` y el backend ve ese host. En ese caso hay que reenviar el host de la organización en `X-Forwarded-Host` y activar `DJANGO_USE_X_FORWARDED_HOST=true` (ajuste `USE_X_FORWARDED_HOST` de Django, apagado por defecto), **solo detrás de un proxy de confianza** que sobrescriba esa cabecera (si no, cualquier cliente podría suplantar a otra organización).
- Termina TLS en el proxy y envía `X-Forwarded-Proto: https` (el backend ya lo usa en producción para `SECURE_PROXY_SSL_HEADER`).
- No sirvas `/media/inbox/attachments/` directamente: los adjuntos privados se descargan por `/api/inbox/adjuntos/<mensaje_id>/` con URL firmada.

### `ALLOWED_HOSTS`
Cada dominio registrado debe estar en `DJANGO_ALLOWED_HOSTS` (lista separada por comas); `request.get_host()` lo valida antes de resolver la organización. Un dominio dado de alta en `/plataforma` pero ausente aquí devuelve 400.

### CORS
`DJANGO_CORS_ALLOWED_ORIGINS` debe listar el origen (esquema + dominio) del frontend de cada organización, p. ej. `https://crm.sol.org,https://crm.luna.org`. Con `CORS_ALLOW_CREDENTIALS=True` no se puede usar `*`.

### Lista de comprobación al añadir un dominio
1. DNS apunta al proxy y el certificado cubre el dominio.
2. El proxy reenvía `Host` (o `X-Forwarded-Host` con `DJANGO_USE_X_FORWARDED_HOST=true`).
3. Dominio en `DJANGO_ALLOWED_HOSTS` y su origen en `DJANGO_CORS_ALLOWED_ORIGINS`; reinicia el backend.
4. Dominio registrado en la organización. Comprueba: `curl -H "Host: crm.sol.org" https://<proxy>/api/core/branding/` devuelve la marca de esa organización.
5. Si usas autenticación con Google (`GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`), añade `https://<dominio>/login/google/callback` a los URI de redireccionamiento autorizados en Google Cloud Console.

## 3. Seguridad del administrador de plataforma
- El login exige el código TOTP si el usuario tiene un dispositivo confirmado (prueba `test_login_de_admin_de_plataforma_exige_segundo_factor`).
- Sin dispositivo, el administrador puede iniciar sesión solo para llegar a `/seguridad` y activar el 2FA; no puede operar `/api/plataforma/` hasta confirmarlo y no puede desactivarlo.
- Riesgo residual: quien conozca la contraseña de un administrador de plataforma que aún no activó el 2FA podría registrar su propio dispositivo. Activa el 2FA en el primer inicio de sesión (`seed_admin --plataforma`) y no dejes cuentas de plataforma sin 2FA.

## 4. Usuarios y roles

Hay dos niveles de usuario. El correo es único en toda la plataforma (D4).

| Nivel | Cómo es | Alcance |
|---|---|---|
| Administrador de plataforma | `is_superuser=True`, sin organización | Crea, suspende y supervisa organizaciones desde `/plataforma`; puede «entrar como» soporte. Exige 2FA. No ve los datos de una organización salvo que entre como soporte. |
| Usuario de organización | `organizacion` obligatoria y un `rol` | Solo ve y modifica los datos de su organización. |

Cada organización nueva recibe cuatro roles (`ROLES_BASE` en `apps/core/permissions_catalog.py`) y tres áreas (Comunicaciones, Atención Comunitaria, Programas y Voluntariado). Los roles se pueden editar por organización sin afectar a las demás.

| Rol | Para qué sirve | Permisos principales |
|---|---|---|
| Administrador | Responsable de la organización | Todos los módulos: marca, usuarios, canales, IA, seguridad, Habeas Data. No incluye `plataforma:*` ni `core:respaldo:ver`. |
| Coordinador de Comunicación | Supervisa la atención y las redes | Bandeja completa (`ver_todas`, asignar), canales, campañas, flujos, redes sociales, tableros, áreas. |
| Asesor de Atención | Atención diaria | Responder conversaciones, contactos y casos. Sin canales, campañas ni reportes. |
| Dirección Ejecutiva | Consulta | Solo lectura de bandeja, casos, campañas, tableros y proveedores de IA. |

Reglas:
- Un usuario pertenece a **una** organización. Si una persona trabaja en dos, necesita dos correos distintos.
- El primer administrador se crea con contraseña temporal y `debe_cambiar_password=True`.
- Un usuario con área asignada ve en la bandeja las conversaciones de su área; con `inbox:conversacion:ver_todas` ve todas las de su organización.
- Suspender la organización bloquea a todos sus usuarios.

## 5. Ejemplo: dos organizaciones

Dos organizaciones ficticias para probar el aislamiento: **Fundación Sol** y **Asociación Luna**. Cada una tiene su dominio, su marca y sus datos.

| | Fundación Sol | Asociación Luna |
|---|---|---|
| Slug | `sol` | `luna` |
| Dominio | `crm.sol.org` | `crm.luna.org` |
| Administrador | `admin@sol.org` (Ana Sol) | `admin@luna.org` (Luis Luna) |
| Usuarios demo | `demo.*@sol.example.org` | `demo.*@luna.example.org` |

Alta en desarrollo (con `APP_ENV` distinto de `production`):

```bash
cd backend
uv run python manage.py seed_admin --plataforma --email plataforma@cible.org

uv run python manage.py crear_organizacion --nombre "Fundación Sol" --slug sol \
  --dominio crm.sol.org --admin-email admin@sol.org --admin-nombre "Ana Sol"
uv run python manage.py crear_organizacion --nombre "Asociación Luna" --slug luna \
  --dominio crm.luna.org --admin-email admin@luna.org --admin-nombre "Luis Luna"

uv run python manage.py seed_demo --organizacion sol
uv run python manage.py seed_demo --organizacion luna
```

Cada `crear_organizacion` imprime la contraseña temporal del administrador **una sola vez**. Los usuarios demo comparten la contraseña `DemoCRM2026!` y existen solo en desarrollo.

Para probarlo en local sin DNS, añade a `/etc/hosts`:

```
127.0.0.1 crm.sol.org crm.luna.org
```

y agrega ambos dominios a `DJANGO_ALLOWED_HOSTS` y sus orígenes a `DJANGO_CORS_ALLOWED_ORIGINS` (ver sección 2).

Comprobaciones de aislamiento:
1. `http://crm.sol.org:3000` y `http://crm.luna.org:3000` muestran el login con la marca de cada organización.
2. `admin@sol.org` no puede iniciar sesión en `crm.luna.org`.
3. Una conversación creada en Sol no aparece en Luna.
4. Suspender Luna desde `/plataforma` no afecta a Sol.
