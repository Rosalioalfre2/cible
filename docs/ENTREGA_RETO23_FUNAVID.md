# Entrega · Reto 23 · Rosalío Alfredo Monterrosa Valle

**Máster en Inteligencia Artificial · UNIR · FUNAVID**
**Producto:** Cible, CRM propio de código abierto para FUNAVID (este repositorio).
**Fecha de corte:** 12/12/2026.

## 1. Contexto y alcance

- El **plan operativo del 06/11/2026** pidió un sistema propio con CRM y ERP en la misma base de datos (PostgreSQL), con roles, alertas, formulario web, respaldos, tablero, manuales y pruebas. Cible es ese sistema.
- El **anexo del 15/11/2026** prioriza Aumentados con la campaña de Navidad y pide auditar y aprovechar el código propio como activo técnico futuro, con exportación para no digitar dos veces. Cible cumple ese papel: es el CRM propio de FUNAVID para la siguiente fase, ya con los tableros de Navidad, convenios, proyectos y voluntariado, y con exportación a Excel/CSV.
- No se incluyen datos de niños, familias ni historias clínicas.

## 2. Qué funciona (con evidencia)

| Requisito del plan | Estado | Evidencia |
|---|---|---|
| Base PostgreSQL, varios usuarios a la vez | ✅ | `docker-compose.yml` (PostgreSQL 16) |
| Inicio de sesión, roles y permisos, bloqueo tras intentos fallidos (15 min), 2FA, inicio con Google | ✅ | Pruebas `backend/apps/core/test_*.py` |
| Auditoría e historial de cambios por ficha | ✅ | Bitácora de Auditoría; `simple_history` |
| Contactos y organizaciones aliadas, campos dinámicos, Habeas Data | ✅ | Contactos 360° |
| Duplicados por correo y teléfono, fusión sin perder historial | ✅ | `apps/contacts/duplicados.py` y sus pruebas |
| Alianzas por etapas (Kanban, lista, calendario) | ✅ | Tablero *Convenios y alianzas* |
| **Donaciones, convenios, proyectos y voluntariado** (operación tipo ERP) | ✅ | Comando `configurar_funavid` y prueba `test_configurar_funavid_es_idempotente` |
| Alertas con semáforo (vencidas, hoy, al día) y SLA por etapa | ✅ | Próximas actividades; prueba `test_activities_semaphore_*` |
| **Tablero de indicadores para la Dirección** (verde, amarillo, rojo) | ✅ | Página **Indicadores**, `docs/capturas/indicadores.png`, prueba `test_indicadores_por_tablero_y_etapa` |
| Trazabilidad de la prospección (fuente, fecha, estado, motivo de descarte, evidencia) | ✅ | Campos de verificación y plantilla `docs/plantillas/prospectos_navidad_2026.csv`, prueba `test_plantilla_prospectos_navidad_se_importa` |
| Importación con simulación previa y exportación a Excel | ✅ | Importar datos; Contactos → Exportar |
| Chat o formulario para incrustar en funavid.org | ✅ código / ⏳ instalación | Canales → Instalar en mi sitio |
| Respaldo diario automático, verificación y restauración | ✅ por comando | `infra/backup/` |
| Modo seguro: no se envía nada externo sin autorización | ✅ | `OUTBOUND_MODE=captura` |
| Pruebas automáticas e integración continua | ✅ | Backend: 267 pruebas aprobadas; frontend: typecheck, lint, permisos y build |
| Manual de usuario, técnico y de despliegue | ✅ | `docs/MANUAL_USUARIO.md`, `docs/MANUAL_TECNICO_FUNAVID.md`, `docs/DESPLIEGUE_FUNAVID.md` |

## 3. Pendientes y de qué dependen

| Pendiente | Depende de | Ruta alternativa mientras tanto |
|---|---|---|
| Instalación en un servidor con dirección web de FUNAVID | Autorización del gasto y cuenta de FUNAVID | Demostración en vivo; la guía `DESPLIEGUE_FUNAVID.md` está lista para ejecutarse en 1 a 2 h |
| Instalar el chat en funavid.org | Acceso a WordPress autorizado por la Dirección | Probado con `/webchat-test.html` |
| Carga de datos reales autorizados (empresas de Navidad) | Autorización escrita de la Dirección | Plantilla CSV lista; demostración con datos ficticios marcados como tales |
| Botones de "Generar respaldo" y "Restaurar" en la interfaz | Desarrollo adicional | La pantalla Respaldos muestra el estado; generar y restaurar se hace por comando (manual técnico) |
| Campos de donación (tipo, valor, soporte) como formulario propio | Desarrollo adicional | Se guardan en la descripción con un formato fijo (manual de usuario, tarea 6); la API ya los admite en `datos_extra` |
| Conexión con Aumentados | Exportación o API del proveedor | Exportación CSV de contactos para importar en ambos sistemas |
| Videos de operación | Grabación | Guion: entrar → crear contacto → caso de donación → actividad → Indicadores → exportar |

## 4. Cómo verificarlo (Dirección)

1. Entrar con su usuario y comprobar que sin sesión no se ve nada.
2. Crear un contacto y un caso en *Donaciones Navidad 2026*.
3. Programar una actividad con fecha de ayer y ver el **rojo** en **Indicadores**.
4. Mover el caso a *Recibida* y ver que el conteo cambia.
5. Exportar los contactos a Excel.

## 5. Horas

| Bloque | Horas | Evidencia |
|---|---|---|
| Bloque inicial reconocido | 10 | Correo de la Dirección (plan del 06/11/2026) |
| Desarrollo de Cible del 06/11 al 12/12 | *(completar)* | Historial de commits, pruebas y documentación |
| **Total** | *(completar)* / 96 | |
