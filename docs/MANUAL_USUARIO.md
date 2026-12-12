# Manual de usuario · Cible para FUNAVID

Guía para el equipo de FUNAVID. No necesitas saber de tecnología. Cada tarea indica en qué menú entrar y qué botón usar.

> **Regla de oro:** no cargues datos de niños, familias ni historias clínicas. El sistema es solo para aliados, donantes, voluntarios y convocatorias.

## 0. Entrar al sistema

1. Abre en el navegador o en el celular la dirección del sistema (por ejemplo `https://crm.funavid.org`).
2. Escribe tu **correo** y tu **contraseña** y pulsa **Iniciar sesión**.
3. Si tienes activada la verificación en dos pasos, escribe el código de 6 dígitos de tu aplicación autenticadora.
4. Para activar la verificación en dos pasos ve a **Mi Seguridad y 2FA**. Es obligatoria para la Dirección.

Si escribes mal la contraseña varias veces, el sistema bloquea el acceso un tiempo. Espera o pide a un administrador que revise tu usuario en **Usuarios**.

## Tableros disponibles

| Tablero | Para qué sirve |
|---|---|
| **Donaciones Navidad 2026** | Solicitada → Respondida → Comprometida → Recibida → Soporte archivado → Agradecida (o No aplica / Rechazada) |
| **Convenios y alianzas** | Prospecto → Contactado → Reunión → Propuesta → Negociación → Convenio firmado → Seguimiento → Renovación |
| **Proyectos y convocatorias** | Identificada → Elegible → En preparación → Presentada → Aprobada / Rechazada |
| **Voluntariado** | Interesado → Contactado → Inducción → Activo / No continúa |
| **Seguimiento de Casos** | Solicitudes generales de atención |

## Tarea 1 · Crear un contacto

1. Menú **Contactos 360°** → botón **Nuevo contacto**.
2. Escribe nombre, apellido, teléfono y correo. En **Organización aliada** escribe la empresa a la que pertenece.
3. Si el contacto viene de prospección, llena también los campos de verificación: **Fuente de verificación** (RUES, sitio web oficial…), **Fecha de verificación**, **Estado de verificación** (Verificado / Por verificar / Descartado) y, si aplica, el **Motivo de descarte**.
4. Pulsa **Guardar**.

Si el sistema detecta un posible duplicado (mismo correo o teléfono), lo verás en **Contactos 360° → Duplicados**, donde puedes fusionarlos sin perder el historial.

**Cargar muchos contactos a la vez:** usa **Importar datos** con la plantilla `docs/plantillas/prospectos_navidad_2026.csv`. Borra la fila de ejemplo antes de importar y prueba primero con la opción de simulación.

## Tarea 2 · Asignar un responsable

1. Menú **Tablero de Seguimiento** → elige el tablero arriba (por ejemplo *Donaciones Navidad 2026*).
2. Pulsa **Nuevo caso**, o abre un caso existente.
3. En **Responsable** elige a la persona del equipo. Guarda.

## Tarea 3 · Programar un seguimiento (próxima acción)

1. Abre el caso en el Tablero de Seguimiento.
2. En la pestaña **Próximas Actividades**, agenda una actividad: tipo (Llamada, Reunión, Seguimiento…), resumen y fecha (dd/mm/yyyy).
3. El semáforo del caso cambia de color: **verde** (a tiempo), **amarillo** (vence hoy) y **rojo** (vencida).
4. Cuando la hagas, márcala como **completada** y escribe el resultado.

> Todo caso abierto debe tener una próxima acción. La página **Indicadores** muestra cuántos casos están "sin próxima acción".

## Tarea 4 · Convertir un contacto en aliado

1. En **Tablero de Seguimiento**, elige el tablero **Convenios y alianzas** → **Nuevo caso**.
2. Selecciona el **Contacto** y su **Organización aliada**.
3. Mueve el caso por las etapas a medida que avanza: arrastra la tarjeta en el Kanban o usa **Mover a: …**.
4. Cuando se firme el convenio, muévelo a **Convenio firmado**. Guarda el enlace del documento firmado del Drive de FUNAVID en la descripción del caso.

## Tarea 5 · Registrar una actividad

Las reuniones, llamadas y visitas se registran como **actividades** del caso (tarea 3) o como **Nota interna** en el historial del caso. Ahí quedan con fecha, persona y resultado.

## Tarea 6 · Registrar una donación

1. **Tablero de Seguimiento** → tablero **Donaciones Navidad 2026** → **Nuevo caso**.
2. **Título:** qué se pide o se recibe y quién lo da. Ejemplo: *"20 mercados – Empresa X"*.
3. Elige el **Contacto** y la **Organización aliada**, y escoge un **Responsable**.
4. En **Descripción** copia este formato y llénalo:

   ```
   Tipo: dinero / especie / servicio / espacio / trabajo
   Valor o cantidad:
   Campaña: Navidad 2026
   Destino:
   Soporte (enlace Drive FUNAVID):
   Agradecimiento pendiente: sí / no
   ```
5. Avanza el caso por las etapas: **Solicitada → Respondida → Comprometida → Recibida → Soporte archivado → Agradecida**.

> Un **ofrecimiento no es una donación recibida**. Solo mueve a **Recibida** lo que realmente llegó, y adjunta el enlace al soporte o al formato de recepción firmado.

## Tarea 7 · Consultar los indicadores

1. Menú **Indicadores**.
2. Cada tablero muestra el total de casos, los abiertos, los cerrados con éxito, los descartados y cuántos hay en cada etapa.
3. El color de arriba a la derecha resume el estado: **Rojo** (hay seguimientos vencidos), **Amarillo** (vencen hoy o hay casos sin próxima acción) y **Verde** (al día).
4. Para el reporte de Navidad lee el tablero *Donaciones Navidad 2026*: solicitadas, respondidas, comprometidas, recibidas y agradecidas. Lo que falta es lo que sigue en Solicitada o Comprometida.

## Tarea 8 · Respaldo y exportación

- **Respaldo automático:** el sistema hace una copia completa todos los días. En **Respaldos** puedes ver cuándo se hizo la última y si está correcta.
- **Exportar contactos:** **Contactos 360°** → botón **Exportar** (Excel). Sirve para tener una copia propia o para pasar los datos a otro sistema.
- **Restaurar** una copia es una tarea técnica: sigue el *Manual técnico* o pídesela a la persona técnica de turno.

## Qué hacer si algo falla

| Problema | Qué hacer |
|---|---|
| No puedo entrar | Revisa el correo y las mayúsculas de la contraseña. Si estás bloqueado, espera 15 minutos o pide a un administrador que revise tu usuario. |
| La página no carga | Recarga. Si sigue igual, revisa la página de estado del sistema (arriba debe decir "En servicio") y avisa a la Dirección. |
| Veo un contacto repetido | **Contactos 360° → Duplicados** → fusionar. |
| Borré o cambié algo por error | Cada ficha guarda un historial de cambios. Pide a un administrador que lo revise en la **Bitácora de Auditoría**. |
| El sistema está caído | Avisa a la Dirección. La persona técnica sigue el *Manual técnico*, sección "Si algo falla". |
