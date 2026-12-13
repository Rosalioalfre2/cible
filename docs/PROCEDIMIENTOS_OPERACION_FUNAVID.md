# Procedimientos de operación · Cible en FUNAVID

Para quien opera Cible sin el desarrollador. Los comandos de recuperación, mantenimiento y actualización están en `MANUAL_TECNICO_FUNAVID.md`; aquí solo se indica cuándo usarlos.

## 1. Pausa

| Qué pausar | Cómo | Cómo reanudar |
|---|---|---|
| El bot en **una conversación** | Bandeja Omnicanal → abrir la conversación → «Pausar bot» (minutos o hasta reanudar a mano) | Botón «Reanudar bot» |
| Los **envíos externos** (todo el sistema) | En `.env` poner `OUTBOUND_MODE=captura` y ejecutar `docker compose up -d backend`. Los mensajes quedan guardados en Canales → «Capturas de envío» y no salen | Volver a `OUTBOUND_MODE=live` solo con autorización de la Dirección |
| Un **canal** | Configuración de Canales → «Desconectar» en la tarjeta del canal | «Probar» y reconectar |
| **Todo el servidor** (mantenimiento) | `docker compose stop backend evolution frontend` (deja `postgres` encendido) | `docker compose up -d` |

## 2. Mantenimiento, recuperación y exportación

| Situación | Qué hacer | Dónde está el detalle |
|---|---|---|
| Cambiar de versión | Respaldo manual primero y luego actualizar | Manual técnico, sección 6 |
| Falla o datos dañados | Restaurar el último respaldo verificado | Manual técnico, sección 5 |
| Algo no abre o da error | Tabla de síntomas | Manual técnico, sección 7 |
| Revisar que el respaldo diario existe | Pantalla Respaldos: debe haber una fila «Verificado» con fecha de ayer o de hoy | Video 11 |
| Sacar datos para otro sistema | Contactos → Exportar; Reportes → «Exportar Excel» | Videos 06 y 10 |

Regla: antes de pausar el servidor, restaurar o actualizar, hacer un respaldo manual y confirmar que aparece en Respaldos.

## 3. Conexiones que solo hace el proveedor

Estas conexiones necesitan cuentas y permisos de FUNAVID ante Meta; no se pueden completar desde Cible sin ellos. Se solicitan por escrito a la Dirección o a quien administre las cuentas.

### Facebook Messenger e Instagram (mensajes directos y comentarios)
Cible tiene canales `Facebook Messenger` e `Instagram`. Se necesita, de parte de FUNAVID:
1. Acceso de administrador a la **página de Facebook** de FUNAVID y a la **cuenta de Instagram profesional** vinculada a ella.
2. Una **app de Meta for Developers** en modo producción, con los permisos de mensajería de la página y de Instagram aprobados por Meta (revisión de la app).
3. El **token de acceso de la página** y el **App Secret** de esa app.
4. Registrar en la app de Meta la **URL de webhook** y el **token de verificación** que muestra Cible en Configuración de Canales para cada canal.

Responsable de FUNAVID: quien administre la página y la app. Cible verifica la firma de Meta (HMAC) en cada mensaje que llega.

### TikTok
Cible **no tiene** un canal de TikTok. Hoy no es posible conectarlo; no se debe prometer. Mientras tanto, los contactos que lleguen por TikTok se registran a mano en Contactos 360° con la fuente «TikTok». Si la Dirección lo prioriza, es un desarrollo nuevo y debe presupuestarse aparte.

## 4. Pendientes que no dependen de este documento
- Pipeline de Navidad con datos reales: requiere la autorización escrita de la Dirección para cargar las empresas (ver `ENTREGA_RETO23_FUNAVID.md`, sección 3).
- Reporte de Navidad (solicitados, respondidos, comprometidos, recibidos, faltantes): se genera con datos reales cargados; con datos de demostración no tiene valor.
