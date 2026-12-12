# Despliegue de Cible en un servidor de FUNAVID

Pasos para dejar el sistema en línea en una dirección web segura (HTTPS), a nombre de FUNAVID. Tiempo estimado: 1 a 2 horas, una vez que el servidor y el dominio estén disponibles.

## 0. Antes de empezar (lo autoriza la Dirección)

- [ ] Gasto autorizado: un VPS de 2 vCPU y 4 GB de RAM (entre 6 y 24 USD al mes según el proveedor), **creado con el correo institucional y el medio de pago de FUNAVID**.
- [ ] Acceso al DNS de `funavid.org` para crear `crm.funavid.org` y `api.crm.funavid.org`.
- [ ] La Dirección guarda la contraseña o llave del servidor. El técnico entra con su propio usuario y se le quita el acceso al terminar.

## 1. Preparar el servidor (Ubuntu 24.04)

```bash
apt update && apt upgrade -y
curl -fsSL https://get.docker.com | sh
ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw --force enable   # 3000 y 8000 quedan cerrados al público
```

## 2. DNS

Crea dos registros **A** que apunten a la IP del servidor:

- `crm.funavid.org` → interfaz
- `api.crm.funavid.org` → API

## 3. Instalar Cible

```bash
git clone https://github.com/Rosalioalfre2/cible.git && cd cible
./scripts/generar-env.sh
```

En `.env` ajusta lo indicado en la sección 2 del [Manual técnico](MANUAL_TECNICO_FUNAVID.md). Como las funciones de FUNAVID (tableros e indicadores) son posteriores a `v0.1.0`, **compila desde el código** hasta que se publique una versión nueva:

```bash
docker compose -f docker-compose.yml up -d --build
docker compose exec backend python manage.py configurar_funavid
```

## 4. HTTPS con Caddy

Crea `/etc/caddy/Caddyfile`:

```
crm.funavid.org {
    reverse_proxy localhost:3000
}

api.crm.funavid.org {
    reverse_proxy localhost:8000
}
```

```bash
apt install -y caddy
systemctl reload caddy      # Caddy obtiene y renueva solo los certificados HTTPS
```

## 5. Verificación de entrega

- [ ] `https://crm.funavid.org` abre y pide usuario y contraseña. Sin sesión no se ve ningún dato.
- [ ] La Dirección entra desde su computador y su celular con su propio usuario y activa 2FA.
- [ ] `docker compose exec -T postgres /infra/backup/backup.sh` termina sin errores y el respaldo aparece en **Respaldos**.
- [ ] Una restauración de prueba en un contenedor limpio funciona (`infra/backup/verify_restore_clean_container.sh`).
- [ ] La copia fuera del servidor está configurada en `BACKUP_OFFSITE_CMD`.
- [ ] El chat de funavid.org entrega mensajes en la **Bandeja Omnicanal**.
- [ ] Están configurados el aviso de caída (por ejemplo UptimeRobot gratuito sobre `https://api.crm.funavid.org/api/core/health/`, con alertas al correo de la Dirección) y el pago automático del servidor.
- [ ] Al terminar, se retiran los accesos de dueño del técnico.
