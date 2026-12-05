# Política de seguridad

Cible maneja datos personales y credenciales de canales de mensajería, así que tomamos las vulnerabilidades en serio.

## Cómo reportar una vulnerabilidad

**No abras un issue público.** Usa el reporte privado de GitHub:

1. Ve a la pestaña **Security** del repositorio.
2. Pulsa **Report a vulnerability**.
3. Describe el problema, cómo reproducirlo y qué impacto tiene.

Responderemos en cuanto sea posible, sin plazos garantizados: es un proyecto mantenido por voluntarios. Te pedimos que nos des un tiempo razonable para corregirlo antes de divulgarlo.

## Versiones con soporte

Cible está en alfa. Solo se corrige la rama `main`.

## Qué consideramos vulnerabilidad

- Saltarse la autenticación, los permisos o el aislamiento entre organizaciones.
- Webhooks que aceptan peticiones sin verificar firma o secreto.
- Exposición de credenciales cifradas, tokens o datos de contactos.
- Inyección de código o de comandos, y subida de archivos peligrosos.

## Para quien despliega Cible

- Genera siempre secretos propios con `scripts/generar-env.sh` y no los reutilices.
- Pon el sistema detrás de HTTPS y activa `APP_ENV=production`.
- Haz respaldos y prueba la restauración (ver `infra/backup/README.md`).
- Usa `OUTBOUND_MODE=live` solo cuando de verdad quieras enviar mensajes reales.
