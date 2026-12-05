"""Datos de prueba realistas (ONG de El Salvador) para probar el CRM a mano.

Idempotente (get_or_create por clave natural). `--reset` borra solo lo creado por el demo.
Marcadores: correos `demo.*@example.org`, notas/descripciones que empiezan con `[DEMO]`,
canales y proveedor con nombre `Demo ...`, `datos_extra["demo"]` en casos.
No envía nada externo: los canales no tienen credenciales y OUTBOUND_MODE sigue en captura.
"""

import random
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

M = "[DEMO]"
PASSWORD = "DemoCRM2026!"
NOMBRES = ["María", "José", "Ana", "Carlos", "Sofía", "Luis", "Karla", "Miguel", "Gabriela", "Roberto",
           "Daniela", "Fernando", "Lucía", "Jorge", "Verónica", "Walter", "Mónica", "Ernesto", "Claudia", "Óscar"]
APELLIDOS = ["Hernández", "Martínez", "López", "Rodríguez", "Ramírez", "Flores", "Guardado", "Menjívar",
             "Argueta", "Portillo", "Cruz", "Amaya", "Rivas", "Villalta", "Escobar", "Alvarado"]
CIUDADES = ["San Salvador", "Santa Tecla", "Soyapango", "San Miguel", "Santa Ana", "Sonsonate", "Usulután", "La Unión"]
ALIADAS = [("Fundación Esperanza Cuscatleca", "FEC", "Educación"), ("Asociación Manos Solidarias", "AMS", "Salud"),
           ("Cooperativa Mujeres del Lempa", "CML", "Desarrollo económico"), ("Red Juvenil Cuscatlán", "RJC", "Juventud"),
           ("Alcaldía Municipal de Nahuizalco", "AMN", "Gobierno local"), ("Colectivo Ambiental Jiboa", "CAJ", "Medio ambiente")]
ETIQUETAS = [("Voluntario", "#0d9488"), ("Donante", "#2563eb"), ("Beneficiario", "#f59e0b"),
             ("Prensa", "#7c3aed"), ("Aliado", "#10b981"), ("Joven", "#ec4899")]
USUARIOS = [("Patricia Mejía", "Coordinador de Comunicación", "Comunicaciones"),
            ("Ricardo Henríquez", "Asesor de Atención", "Atención Comunitaria"),
            ("Lorena Barrera", "Asesor de Atención", "Atención Comunitaria"),
            ("Mauricio Quintanilla", "Asesor de Atención", "Programas y Voluntariado"),
            ("Alejandra Ponce", "Dirección Ejecutiva", "Comunicaciones")]
ENTRANTES = ["Hola, buenas tardes. ¿Cómo puedo inscribirme como voluntario?", "¿Cuándo es el próximo taller en San Miguel?",
             "Quiero hacer una donación, ¿a qué cuenta puedo depositar?", "Necesito información sobre el programa de becas.",
             "Gracias por la atención, ya recibí el kit.", "¿Tienen horarios de atención los sábados?",
             "Mi hijo participó en el campamento y quiero el certificado.", "Buenos días, me interesa una alianza con su ONG."]
SALIENTES = ["¡Hola! Gracias por escribirnos. Con gusto te ayudamos.", "El próximo taller es el sábado a las 9:00 a. m.",
             "Te compartimos los datos por correo. ¿Algo más en que podamos ayudarte?", "Quedamos atentos a tu confirmación."]


class Command(BaseCommand):
    help = "Crea datos de prueba para el CRM (idempotente; --reset borra solo lo del demo)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Borra solo los datos creados por el demo y sale.")
        parser.add_argument("--organizacion", default="", help="Slug o ID de la organización destino (por defecto, la primera activa).")

    def handle(self, *args, **opts):
        if getattr(settings, "APP_ENV", "") == "production":
            raise CommandError("seed_demo se niega a correr con APP_ENV=production.")
        from apps.core.models import Organization

        ident = (opts["organizacion"] or "").strip()
        if ident:
            filtro = {"pk": int(ident)} if ident.isdigit() else {"slug__iexact": ident}
            self.org = Organization.objects.filter(**filtro).first()
            if not self.org:
                raise CommandError(f"Organización no encontrada: {ident}")
        else:
            self.org = Organization.objects.filter(estado=Organization.Estado.ACTIVA).order_by("id").first()
        if not self.org:
            raise CommandError("No hay organización. Ejecuta migrate y seed_permisos primero.")
        # El correo es único global (D4): cada organización demo usa su propio subdominio.
        self.dominio = f"{self.org.slug}.example.org" if ident else "example.org"
        self.rng = random.Random(42)
        self.ahora = timezone.now()
        if opts["reset"]:
            return self._reset()
        self.stats = {}
        for paso in (self.usuarios, self.contactos, self.canales, self.inbox, self.casos,
                     self.campanas, self.ia, self.social, self.flujos):
            try:
                paso()
            except ImportError as exc:  # app ausente en este checkout
                self.stdout.write(self.style.WARNING(f"Omitido {paso.__name__}: {exc}"))
        self.stdout.write(self.style.SUCCESS(f"Demo listo. Usuarios demo: demo.*@{self.dominio} / {PASSWORD}"))
        self.stdout.write(f"Creados en esta corrida: {self.stats or 'nada nuevo'}")

    # -- utilidades --
    def _n(self, clave, creado):
        if creado:
            self.stats[clave] = self.stats.get(clave, 0) + 1

    def _fecha(self, obj, **campos):
        """Retrocede campos auto_now_add (solo se puede con update)."""
        type(obj).objects.filter(pk=obj.pk).update(**campos)

    # -- reset --
    def _reset(self):
        from apps.ai_engine.models import (
            AIPrompt,
            AIProviderConfig,
            AITaskRoute,
            AIUsageLog,
            KnowledgeDocument,
        )
        from apps.campaigns.models import Campaign, Sequence, SequenceEnrollment
        from apps.channels.models import Channel
        from apps.contacts.models import (
            AlliedOrganization,
            Contact,
            ContactTag,
            CustomFieldDefinition,
        )
        from apps.core.models import User
        from apps.crm.models import Case
        from apps.flows.models import Flow
        from apps.inbox.models import QuickReply, SLAPolicy
        from apps.social.models import CommentRule, ScheduledPost

        canales = Channel.objects.filter(organizacion=self.org, nombre__startswith="Demo ")
        prov = AIProviderConfig.objects.filter(organizacion=self.org, nombre__startswith="Demo ")
        borrados = [
            Flow.objects.filter(organizacion=self.org, descripcion__startswith=M).delete(),
            Case.objects.filter(organizacion=self.org, datos_extra__demo=True).delete(),
            Campaign.objects.filter(canal__in=canales).delete(),
            SequenceEnrollment.objects.filter(secuencia__canal__in=canales).delete(),
            Sequence.objects.filter(canal__in=canales).delete(),
            ScheduledPost.objects.filter(canal__in=canales).delete(),
            CommentRule.objects.filter(organizacion=self.org, nombre__startswith=M).delete(),
            # conversaciones (PROTECT sobre canal): se borran con sus mensajes, notas y CSAT
            *[c.conversaciones.all().delete() for c in canales],
            canales.delete(),
            QuickReply.objects.filter(organizacion=self.org, categoria="Demo").delete(),
            SLAPolicy.objects.filter(organizacion=self.org, nombre__startswith="Demo ").delete(),
            Contact.objects.filter(organizacion=self.org, notas__startswith=M).delete(),
            AlliedOrganization.objects.filter(organizacion=self.org, notas__startswith=M).delete(),
            ContactTag.objects.filter(organizacion=self.org, descripcion__startswith=M).delete(),
            CustomFieldDefinition.objects.filter(organizacion=self.org, etiqueta__endswith=" (demo)").delete(),
            AIUsageLog.objects.filter(proveedor__in=prov).delete(),
            AITaskRoute.objects.filter(proveedor__in=prov).delete(),
            KnowledgeDocument.objects.filter(organizacion=self.org, fuente__startswith="demo:").delete(),
            AIPrompt.objects.filter(organizacion=self.org, clave__startswith="demo-").delete(),
            prov.delete(),
            User.objects.filter(organizacion=self.org, email__startswith="demo.", email__endswith=f"@{self.dominio}").delete(),
        ]
        total = sum(b[0] for b in borrados)
        self.stdout.write(self.style.SUCCESS(f"Demo eliminado ({total} filas, incluidas cascadas)."))

    # -- secciones --
    def usuarios(self):
        from apps.core.models import Department, Role, User

        self.usr = []
        for nombre, rol, area in USUARIOS:
            email = f"demo.{nombre.split()[0].lower()}@{self.dominio}".replace("í", "i").replace("á", "a")
            u, c = User.objects.get_or_create(email=email, defaults={
                "username": email, "nombre_completo": nombre, "organizacion": self.org,
                "rol": Role.objects.filter(organizacion=self.org, nombre=rol).first(),
                "telefono": f"+503 7000 10{len(self.usr):02d}"})
            if c:
                u.set_password(PASSWORD)
                u.save()
                dep = Department.objects.filter(organizacion=self.org, nombre=area).first()
                if dep:
                    u.departamentos.add(dep)
            self._n("usuarios", c)
            self.usr.append(u)
        self.deptos = list(Department.objects.filter(organizacion=self.org))

    def contactos(self):
        from apps.contacts.models import (
            AlliedOrganization,
            Contact,
            ContactTag,
            CustomFieldDefinition,
            HabeasDataRecord,
        )

        for i, (n, sig, sector) in enumerate(ALIADAS):
            _, c = AlliedOrganization.objects.get_or_create(
                organizacion=self.org, nombre=n, defaults={
                    "siglas": sig, "sector": sector, "tipo": "aliada", "correo": f"{sig.lower()}@example.org",
                    "telefono": f"+503 7000 20{i:02d}", "ciudad": CIUDADES[i], "pais": "El Salvador",
                    "notas": f"{M} Organización aliada de ejemplo."})
            self._n("aliadas", c)
        aliadas = list(AlliedOrganization.objects.filter(organizacion=self.org, notas__startswith=M))
        tags = []
        for nombre, color in ETIQUETAS:
            t, c = ContactTag.objects.get_or_create(organizacion=self.org, nombre=nombre,
                                                    defaults={"color": color, "descripcion": f"{M} etiqueta de ejemplo"})
            tags.append(t)
            self._n("etiquetas", c)
        defs = [("area_interes", "Área de interés (demo)", "seleccion", ["Educación", "Salud", "Ambiente", "Juventud"]),
                ("es_voluntario", "Es voluntario (demo)", "booleano", []),
                ("ultimo_taller", "Último taller (demo)", "fecha", [])]
        for orden, (clave, et, tipo, ops) in enumerate(defs):
            CustomFieldDefinition.objects.get_or_create(
                organizacion=self.org, entidad="contacto", clave=clave,
                defaults={"etiqueta": et, "tipo": tipo, "opciones": ops, "orden": orden})
        self.contacts = []
        for i in range(40):
            nom, ape = NOMBRES[i % 20], APELLIDOS[(i * 3) % 16]
            tel = f"+503 7000 {i + 1:04d}"
            estado = "opt_out" if i % 8 == 7 else ("pendiente" if i % 6 == 5 else "opt_in")
            ct, c = Contact.objects.get_or_create(
                organizacion=self.org, correo=f"demo.contacto{i + 1:02d}@example.org", defaults={
                    "nombre": nom, "apellido": ape, "telefono": tel, "whatsapp_id": tel.replace("+", "").replace(" ", ""),
                    "ciudad": CIUDADES[i % 8], "pais": "El Salvador", "cargo": "" if i % 3 else "Coordinación",
                    "canal_origen": ["whatsapp_qr", "webchat", "manual"][i % 3],
                    "organizacion_aliada": aliadas[i % 6] if i % 4 == 0 else None,
                    "propietario": self.usr[i % len(self.usr)] if self.usr else None,
                    "campos_dinamicos": {"area_interes": defs[0][3][i % 4], "es_voluntario": i % 3 == 0,
                                         "ultimo_taller": (timezone.localdate() - timedelta(days=i * 5)).isoformat()},
                    "notas": f"{M} Contacto ficticio.", "habeas_data_estado": estado,
                    "habeas_data_fecha": None if estado == "pendiente" else self.ahora - timedelta(days=i),
                    "habeas_data_canal": "" if estado == "pendiente" else "webchat"})
            if c:
                ct.etiquetas.set([tags[i % 6], tags[(i + 2) % 6]])
                if estado != "pendiente":
                    HabeasDataRecord.objects.create(organizacion=self.org, contacto=ct, estado=estado,
                                                    canal="webchat", fuente="Formulario de demo")
            self._n("contactos", c)
            self.contacts.append(ct)

    def canales(self):
        from apps.channels.models import Channel

        spec = [("Demo Chat Web", "webchat"), ("Demo WhatsApp QR", "whatsapp_qr"), ("Demo Facebook", "messenger")]
        self.ch = {}
        for nombre, tipo in spec:
            # Sin credenciales, desconectados; el webhook token se genera solo.
            ch, c = Channel.objects.get_or_create(
                organizacion=self.org, nombre=nombre, defaults={
                    "tipo": tipo, "estado": "desconectado",
                    "mensaje_bienvenida": "¡Hola! Gracias por escribirnos, en breve te atendemos."})
            self.ch[tipo] = ch
            self._n("canales", c)

    def inbox(self):
        from apps.campaigns.models import CsatResponse
        from apps.inbox.models import Conversation, InternalNote, Message, QuickReply, SLAPolicy

        sla, c = SLAPolicy.objects.get_or_create(organizacion=self.org, nombre="Demo SLA estándar", defaults={
            "primera_respuesta_minutos": 15, "resolucion_minutos": 240})
        self._n("sla", c)
        for atajo, titulo, txt in [("gracias", "Agradecimiento", "¡Gracias por comunicarte con nosotros! Que tengas un excelente día."),
                                   ("horario", "Horario de atención", "Atendemos de lunes a viernes de 8:00 a. m. a 4:00 p. m."),
                                   ("voluntariado", "Voluntariado", "Para ser voluntario completa el formulario y te contactaremos.")]:
            _, c = QuickReply.objects.get_or_create(organizacion=self.org, atajo=f"demo-{atajo}", defaults={
                "titulo": titulo, "contenido": txt, "categoria": "Demo"})
            self._n("respuestas_rapidas", c)
        estados = ["abierta"] * 9 + ["pendiente"] * 5 + ["resuelta"] * 6 + ["cerrada"] * 5
        prios = ["normal", "normal", "alta", "baja", "urgente"]
        self.convs = []
        for i in range(25):
            ct = self.contacts[i]
            canal = self.ch["webchat" if i % 2 == 0 else "whatsapp_qr"]
            ext = f"demo-web-{i + 1}" if canal.tipo == "webchat" else ct.whatsapp_id
            est = estados[i]
            inicio = self.ahora - timedelta(days=(i * 28) // 25, hours=self.rng.randint(0, 20))
            conv, c = Conversation.objects.get_or_create(
                organizacion=self.org, canal=canal, contacto_external_id=ext, defaults={
                    "contacto_nombre": ct.nombre_completo or ct.nombre, "contacto_telefono": ct.telefono,
                    "contacto_id_ref": ct.pk, "prioridad": prios[i % 5], "sla_policy": sla,
                    "departamento": self.deptos[i % len(self.deptos)] if self.deptos else None,
                    "asignado_a": None if est == "abierta" and i % 3 == 0 else self.usr[1 + i % 3],
                    "asunto": ENTRANTES[i % 8][:60], "metadata": {"demo": True}})
            self._n("conversaciones", c)
            self.convs.append(conv)
            if not c:
                continue
            demora = self.rng.choice([4, 9, 12, 25, 70])  # minutos hasta primera respuesta
            respondida = est != "abierta" or i % 3 != 0
            msgs = [("entrante", ENTRANTES[i % 8], 0)]
            if respondida:
                msgs += [("saliente", SALIENTES[0], demora), ("entrante", ENTRANTES[(i + 3) % 8], demora + 30),
                         ("saliente", SALIENTES[1 + i % 3], demora + 50)]
            for k, (d, txt, minutos) in enumerate(msgs):
                m = Message.objects.create(
                    organizacion=self.org, conversacion=conv, direccion=d, contenido=txt,
                    autor_usuario=conv.asignado_a if d == "saliente" else None,
                    estado_entrega="recibido" if d == "entrante" else ["leido", "entregado", "capturado", "fallido"][(i + k) % 4],
                    error_detalle="Canal desconectado (demo)" if d == "saliente" and (i + k) % 4 == 3 else "")
                self._fecha(m, creado_en=inicio + timedelta(minutes=minutos))
            if i % 4 == 0:
                InternalNote.objects.create(organizacion=self.org, conversacion=conv, autor=self.usr[0],
                                            contenido="Contacto frecuente; revisar si aplica a programa de becas.")
            ultimo = inicio + timedelta(minutes=msgs[-1][2])
            primera = inicio + timedelta(minutes=demora) if respondida else None
            vence = inicio + timedelta(minutes=sla.primera_respuesta_minutos)
            Conversation.objects.filter(pk=conv.pk).update(
                creado_en=inicio, estado=est, ultimo_mensaje_texto=msgs[-1][1][:300], ultimo_mensaje_en=ultimo,
                ultima_interaccion_entrante_en=inicio, no_leidos=0 if respondida else 1,
                primera_respuesta_en=primera, sla_primera_respuesta_vence_en=vence,
                sla_resolucion_vence_en=inicio + timedelta(minutes=sla.resolucion_minutos),
                sla_incumplido=bool(primera and primera > vence) or (not respondida and vence < self.ahora),
                resuelta_en=ultimo + timedelta(hours=1) if est in ("resuelta", "cerrada") else None)
            if est in ("resuelta", "cerrada"):
                cs = CsatResponse.objects.create(organizacion=self.org, conversacion=conv,
                                                 puntaje=[5, 4, 5, 3, 4, 2][i % 6], comentario="" if i % 2 else "Buena atención.")
                self._fecha(cs, creado_en=ultimo + timedelta(hours=2))
        # Nota: estado se fija con update() para no disparar la encuesta CSAT automática (post_save).

    def casos(self):
        from apps.crm.models import ActivityType, Board, Case, CaseActivity, CaseNote

        board = Board.objects.filter(organizacion=self.org, es_predeterminado=True).first()
        if not board:
            self.stdout.write(self.style.WARNING("Sin tablero: ejecuta seed_crm_base. Casos omitidos."))
            return
        etapas, tipos = list(board.etapas.order_by("orden")), list(ActivityType.objects.filter(organizacion=self.org))
        if not etapas or not tipos:
            return
        titulos = ["Solicitud de beca escolar", "Inscripción de voluntarios en Nahuizalco", "Donación de útiles",
                   "Alianza con Red Juvenil", "Consulta de certificado de campamento", "Entrevista de prensa",
                   "Taller de liderazgo juvenil", "Reclamo por mensaje sin respuesta", "Visita a comunidad", "Convenio con alcaldía"]
        hoy = timezone.localdate()
        for i, t in enumerate(titulos):
            caso = Case.objects.filter(organizacion=self.org, titulo=t, datos_extra__demo=True).first()
            nuevo = caso is None
            if nuevo:
                caso = Case.objects.create(
                    organizacion=self.org, titulo=t, tablero=board, etapa=etapas[i % len(etapas)],
                    contacto=self.contacts[i], asignado_a=self.usr[1 + i % 3], creado_por=self.usr[0],
                    prioridad=["media", "alta", "baja", "urgente"][i % 4], canal_origen="whatsapp_qr",
                    descripcion="Caso de ejemplo para el tablero de seguimiento.", datos_extra={"demo": True},
                    fecha_limite=self.ahora + timedelta(days=i - 3), posicion=i)
                self._fecha(caso, creado_en=self.ahora - timedelta(days=i * 2))
            self._n("casos", nuevo)
            dias = [-3, 0, 2][i % 3]  # vencida / hoy / futura
            _, c = CaseActivity.objects.get_or_create(
                organizacion=self.org, caso=caso, resumen="Llamar para dar seguimiento", defaults={
                    "tipo": tipos[i % len(tipos)], "fecha_vencimiento": hoy + timedelta(days=dias),
                    "asignado_a": caso.asignado_a, "creado_por": self.usr[0]})
            self._n("actividades", c)
            if i % 2 == 0:
                _, c = CaseNote.objects.get_or_create(organizacion=self.org, caso=caso, autor=self.usr[0],
                                                      cuerpo="Se contactó al solicitante, queda pendiente documentación.")
                self._n("notas_caso", c)

    def campanas(self):
        from apps.campaigns.models import (
            Campaign,
            Sequence,
            SequenceEnrollment,
            SequenceStep,
            Template,
        )

        # Las plantillas Meta viven en el canal WhatsApp; aquí el demo usa el canal QR (sin credenciales).
        canal = self.ch["whatsapp_qr"]
        plantillas = []
        for nombre, cat, est, cuerpo in [
                ("bienvenida_voluntarios", "UTILITY", "APPROVED", "Hola {{1}}, gracias por unirte como voluntario."),
                ("recordatorio_taller", "UTILITY", "APPROVED", "Hola {{1}}, te recordamos el taller del {{2}}."),
                ("campana_donacion", "MARKETING", "PENDING", "Hola {{1}}, tu aporte transforma vidas.")]:
            t, c = Template.objects.get_or_create(organizacion=self.org, canal=canal, nombre=nombre, idioma="es", defaults={
                "categoria": cat, "estado": est, "cuerpo": cuerpo, "meta_id": f"demo-{nombre}",
                "componentes": [{"type": "BODY", "text": cuerpo}]})
            plantillas.append(t)
            self._n("plantillas", c)
        camp, c = Campaign.objects.get_or_create(
            organizacion=self.org, canal=canal, nombre="Demo: Jornada de voluntariado (borrador)", defaults={
                "plantilla": plantillas[1], "mensaje": "Te invitamos a nuestra jornada de voluntariado."})
        if c:
            camp.etiquetas.set(list(self.contacts[0].etiquetas.all()[:1]))
        self._n("campanas", c)
        seq, c = Sequence.objects.get_or_create(organizacion=self.org, nombre="Demo: Bienvenida a voluntarios", canal=canal)
        self._n("secuencias", c)
        for orden, (horas, msg) in enumerate([(0, "¡Bienvenido/a a la comunidad!"), (48, "¿Ya conoces nuestros programas?"),
                                              (120, "Cuéntanos en qué área quieres colaborar.")]):
            SequenceStep.objects.get_or_create(secuencia=seq, orden=orden, defaults={"espera_horas": horas, "mensaje": msg})
        for ct in self.contacts[:3]:
            if ct.habeas_data_estado == "opt_in":
                SequenceEnrollment.objects.get_or_create(secuencia=seq, contacto=ct,
                                                         defaults={"proximo_envio_en": self.ahora + timedelta(hours=24)})

    def ia(self):
        from apps.ai_engine.models import (
            FUNCIONES_IA,
            AIPrompt,
            AIProviderConfig,
            AITaskRoute,
            KnowledgeDocument,
        )
        from apps.ai_engine.services import indexar_documento

        # Sin api_key_cifrada => modo mock (no llama a ningún proveedor).
        prov, c = AIProviderConfig.objects.get_or_create(organizacion=self.org, nombre="Demo Mock", defaults={
            "tipo": "openai_compatible", "modelos": ["demo-chat", "demo-embed"],
            "precios": {"demo-chat": {"entrada": 1, "salida": 2}}})
        self._n("proveedor_ia", c)
        for f, _ in FUNCIONES_IA:
            _, c = AITaskRoute.objects.get_or_create(
                organizacion=self.org, funcion=f,
                defaults={"proveedor": prov, "modelo": "demo-embed" if f == "embeddings" else "demo-chat"})
            self._n("rutas_ia", c)
        AIPrompt.objects.get_or_create(organizacion=self.org, clave="demo-saludo", defaults={
            "nombre": "Demo: saludo", "contenido": "Eres el asistente de una ONG salvadoreña. Responde en español, con calidez."})
        docs = [("Preguntas frecuentes de voluntariado",
                 "Para ser voluntario debes tener 16 años o más, completar el formulario y asistir a una cible de inducción. "
                 "Las jornadas se realizan los sábados de 8:00 a. m. a 12:00 m. en distintas comunidades."),
                ("Horarios y sedes",
                 "La sede central está en San Salvador y atiende de lunes a viernes de 8:00 a. m. a 4:00 p. m. "
                 "Las donaciones se reciben por transferencia bancaria o en la oficina.")]
        for titulo, texto in docs:
            doc, c = KnowledgeDocument.objects.get_or_create(
                organizacion=self.org, titulo=titulo, defaults={"contenido": texto, "fuente": "demo:ejemplo"})
            if c:
                indexar_documento(doc)
            self._n("documentos_rag", c)

    def flujos(self):
        from apps.core.models import Department
        from apps.flows.models import Flow, FlowVersion

        flow, c = Flow.objects.get_or_create(
            organizacion=self.org, nombre="Menu principal ONG",
            defaults={"descripcion": f"{M} Menú de bienvenida por WhatsApp"})
        self._n("flujos", c)
        if flow.version_activa_id:
            return
        area = (Department.objects.filter(organizacion=self.org, nombre="Atención Comunitaria").first()
                or Department.objects.filter(organizacion=self.org).order_by("id").first())
        if not area:
            self.stdout.write(self.style.WARNING("Flujo demo omitido: no hay áreas."))
            return

        def nodo(i, kind, **data):
            return {"id": i, "type": kind, "position": {"x": 0, "y": 0}, "data": data}

        def arista(a, b, h=None):
            return {"id": f"{a}-{b}-{h}", "source": a, "target": b, "sourceHandle": h}

        grafo = {
            "nodes": [
                nodo("t", "trigger", tipo="mensaje_entrante"),
                nodo("m", "menu", reintentos=1, opciones=[
                    {"id": "horario", "titulo": "Horario de atención"},
                    {"id": "donar", "titulo": "Cómo donar"},
                    {"id": "persona", "titulo": "Hablar con una persona"}],
                    texto="¡Hola! Soy el asistente de la ONG. Responde con el número o el nombre de la opción:"),
                nodo("h", "mensaje", texto="Atendemos de lunes a viernes de 8:00 a. m. a 4:00 p. m. en San Salvador."),
                nodo("d", "mensaje", texto=(
                    "Para donar:\n1. Transfiere a la cuenta de ejemplo 000-123456-7 (Banco Ejemplo, a nombre de ONG Demo).\n"
                    "2. También puedes donar en línea en https://example.org/donar\n"
                    "3. Envíanos el comprobante por este mismo chat. ¡Gracias!")),
                nodo("a", "mensaje", texto="Te paso con una persona del equipo, en breve te atienden."),
                nodo("p", "derivar", area_id=area.id, mensaje="El contacto pidió hablar con una persona desde el menú."),
            ],
            "edges": [arista("t", "m"), arista("m", "h", "horario"), arista("m", "d", "donar"),
                      arista("m", "a", "persona"), arista("a", "p"), arista("m", "m", "sin_respuesta")],
        }
        v = FlowVersion.objects.create(flow=flow, numero=1, grafo=grafo, estado=FlowVersion.Estado.PUBLICADA,
                                       nota="Demo", publicada_en=self.ahora)
        flow.version_activa, flow.activo = v, True
        flow.save(update_fields=["version_activa", "activo", "actualizado_en"])

    def social(self):
        from apps.social.models import CommentRule, ScheduledPost

        _, c = CommentRule.objects.get_or_create(
            organizacion=self.org, nombre=f"{M} Responder preguntas de voluntariado", defaults={
                "palabras_clave": ["voluntario", "voluntariado"], "accion": "responder",
                "respuesta_texto": "¡Gracias por tu interés! Te enviamos los detalles por mensaje privado.",
                "enviar_dm": True, "dm_texto": "Hola, completa este formulario para ser voluntario."})
        self._n("reglas_comentario", c)
        fb = self.ch["messenger"]
        for _i, (txt, est, dias) in enumerate([("Mañana jornada de limpieza en Jiboa. ¡Te esperamos!", "programada", 1),
                                              ("Nuestro taller de liderazgo juvenil abre inscripciones.", "programada", 4),
                                              ("Borrador: resumen del trimestre.", "borrador", None),
                                              ("Gracias a los 120 voluntarios de este mes.", "publicada", -3)]):
            _, c = ScheduledPost.objects.get_or_create(organizacion=self.org, canal=fb, texto=txt, defaults={
                "estado": est, "programada_en": self.ahora + timedelta(days=dias) if dias is not None else None,
                "publicada_en": self.ahora + timedelta(days=dias) if est == "publicada" else None,
                "creado_por": self.usr[0]})
            self._n("publicaciones", c)
