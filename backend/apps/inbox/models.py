from django.db import models
from simple_history.models import HistoricalRecords

from apps.channels.models import Channel
from apps.core.models import Department, Organization, User
from apps.core.storage import org_inbox_attachment_upload_to
from apps.core.tenancy import OrgScopedManager


class SLAPolicy(models.Model):
    """Política configurable de tiempos de respuesta y resolución (SLA) en PostgreSQL."""

    class Prioridad(models.TextChoices):
        BAJA = "baja", "Baja"
        NORMAL = "normal", "Normal"
        ALTA = "alta", "Alta"
        URGENTE = "urgente", "Urgente"

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="sla_policies"
    )
    nombre = models.CharField(max_length=120)
    departamento = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sla_policies",
    )
    tipo_canal = models.CharField(
        max_length=24, choices=Channel.TipoCanal.choices, blank=True, default=""
    )
    prioridad = models.CharField(
        max_length=16, choices=Prioridad.choices, blank=True, default=""
    )
    primera_respuesta_minutos = models.PositiveIntegerField(default=15)
    resolucion_minutos = models.PositiveIntegerField(default=240)
    alerta_porcentaje = models.PositiveSmallIntegerField(default=80)
    es_default = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Política SLA"
        verbose_name_plural = "Políticas SLA"
        ordering = ["-es_default", "nombre", "id"]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.primera_respuesta_minutos}m / {self.resolucion_minutos}m)"


class ACDRule(models.Model):
    """Regla configurable de distribución automática de conversaciones (ACD)."""

    class Estrategia(models.TextChoices):
        ROUND_ROBIN = "round_robin", "Turnos rotativos (Round-Robin)"
        MENOS_CARGA = "menos_carga", "Menor carga activa"
        MANUAL = "manual", "Manual (sin auto-asignación)"

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="acd_rules"
    )
    nombre = models.CharField(max_length=120)
    departamento = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acd_rules",
    )
    canal = models.ForeignKey(
        Channel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="acd_rules",
    )
    estrategia = models.CharField(
        max_length=24, choices=Estrategia.choices, default=Estrategia.MENOS_CARGA
    )
    max_conversaciones_por_asesor = models.PositiveSmallIntegerField(default=15)
    solo_en_servicio = models.BooleanField(default=True)
    ultimo_asesor_asignado_id = models.BigIntegerField(null=True, blank=True)
    prioridad_orden = models.PositiveSmallIntegerField(default=100)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Regla ACD"
        verbose_name_plural = "Reglas ACD"
        ordering = ["prioridad_orden", "id"]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.get_estrategia_display()})"


class Conversation(models.Model):
    """Conversación omnicanal en la bandeja del equipo."""

    class Estado(models.TextChoices):
        ABIERTA = "abierta", "Abierta"
        PENDIENTE = "pendiente", "Pendiente"
        RESUELTA = "resuelta", "Resuelta"
        CERRADA = "cerrada", "Cerrada"

    class Prioridad(models.TextChoices):
        BAJA = "baja", "Baja"
        NORMAL = "normal", "Normal"
        ALTA = "alta", "Alta"
        URGENTE = "urgente", "Urgente"

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="conversaciones"
    )
    canal = models.ForeignKey(
        Channel, on_delete=models.PROTECT, related_name="conversaciones"
    )
    departamento = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="conversaciones",
    )
    asignado_a = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="conversaciones_asignadas",
    )
    sla_policy = models.ForeignKey(
        SLAPolicy,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="conversaciones",
    )

    # Identidad del remitente / contacto (vinculable con módulo Contactos en Fase 3)
    contacto_external_id = models.CharField(max_length=160, db_index=True)
    contacto_nombre = models.CharField(max_length=160, blank=True, default="")
    contacto_telefono = models.CharField(max_length=40, blank=True, default="")
    contacto_avatar_url = models.URLField(blank=True, default="")
    contacto_id_ref = models.BigIntegerField(null=True, blank=True, db_index=True)

    # Estado, clasificación y metadatos
    estado = models.CharField(
        max_length=20, choices=Estado.choices, default=Estado.ABIERTA, db_index=True
    )
    prioridad = models.CharField(
        max_length=16, choices=Prioridad.choices, default=Prioridad.NORMAL, db_index=True
    )
    asunto = models.CharField(max_length=200, blank=True, default="")
    etiquetas = models.JSONField(default=list, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    # Actividad y ventana 24h WhatsApp
    no_leidos = models.PositiveIntegerField(default=0)
    ultimo_mensaje_texto = models.CharField(max_length=300, blank=True, default="")
    ultimo_mensaje_en = models.DateTimeField(null=True, blank=True, db_index=True)
    ultima_interaccion_entrante_en = models.DateTimeField(null=True, blank=True, db_index=True)

    # Control de pausa del bot (handover humano)
    bot_pausado = models.BooleanField(default=False, db_index=True)
    bot_pausado_hasta = models.DateTimeField(null=True, blank=True)
    bot_pausado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="conversaciones_bot_pausado",
    )
    bot_pausado_motivo = models.CharField(max_length=240, blank=True, default="")

    # Seguimiento de SLA
    primera_respuesta_en = models.DateTimeField(null=True, blank=True)
    resuelta_en = models.DateTimeField(null=True, blank=True)
    sla_primera_respuesta_vence_en = models.DateTimeField(null=True, blank=True, db_index=True)
    sla_resolucion_vence_en = models.DateTimeField(null=True, blank=True, db_index=True)
    sla_incumplido = models.BooleanField(default=False, db_index=True)

    # Control de respuestas automáticas de bienvenida / fuera de horario
    bienvenida_enviada_en = models.DateTimeField(null=True, blank=True)
    fuera_horario_enviado_en = models.DateTimeField(null=True, blank=True)

    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Conversación"
        verbose_name_plural = "Conversaciones"
        ordering = ["-ultimo_mensaje_en", "-creado_en"]
        indexes = [
            models.Index(fields=["organizacion", "canal", "contacto_external_id"]),
            models.Index(fields=["organizacion", "estado", "-ultimo_mensaje_en"]),
            models.Index(fields=["organizacion", "asignado_a", "estado"]),
        ]

    def __str__(self) -> str:
        return f"#{self.id} {self.contacto_nombre or self.contacto_external_id} ({self.canal.tipo})"


class Message(models.Model):
    """Mensaje individual dentro de una conversación omnicanal."""

    class Direccion(models.TextChoices):
        ENTRANTE = "entrante", "Entrante"
        SALIENTE = "saliente", "Saliente"
        SISTEMA = "sistema", "Evento del sistema"

    class TipoMensaje(models.TextChoices):
        TEXT = "text", "Texto"
        IMAGE = "image", "Imagen"
        AUDIO = "audio", "Audio"
        VIDEO = "video", "Video"
        DOCUMENT = "document", "Documento"
        TEMPLATE = "template", "Plantilla Meta"
        INTERACTIVE = "interactive", "Interactivo (Botones/Lista)"
        LOCATION = "location", "Ubicación"
        STICKER = "sticker", "Sticker"
        COMMENT = "comment", "Comentario en publicación"
        SYSTEM = "system", "Sistema"

    class EstadoEntrega(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        CAPTURADO = "capturado", "Capturado (modo seguro)"
        ENVIADO = "enviado", "Enviado"
        ENTREGADO = "entregado", "Entregado"
        LEIDO = "leido", "Leído"
        FALLIDO = "fallido", "Fallido"
        RECIBIDO = "recibido", "Recibido"

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="mensajes"
    )
    conversacion = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="mensajes"
    )
    direccion = models.CharField(max_length=16, choices=Direccion.choices, db_index=True)
    tipo = models.CharField(
        max_length=24, choices=TipoMensaje.choices, default=TipoMensaje.TEXT
    )
    contenido = models.TextField(blank=True, default="")
    archivo = models.FileField(upload_to=org_inbox_attachment_upload_to, blank=True, null=True)
    media_url = models.URLField(max_length=1000, blank=True, default="")
    media_mime = models.CharField(max_length=120, blank=True, default="")
    autor_usuario = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mensajes_enviados",
    )
    es_bot = models.BooleanField(default=False)
    external_message_id = models.CharField(max_length=160, blank=True, default="", db_index=True)
    # Copia de conversacion.canal; permite la restricción única de idempotencia de webhooks.
    canal = models.ForeignKey(
        Channel, on_delete=models.CASCADE, null=True, blank=True, editable=False, related_name="+"
    )
    estado_entrega = models.CharField(
        max_length=20, choices=EstadoEntrega.choices, default=EstadoEntrega.RECIBIDO
    )
    error_detalle = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Mensaje"
        verbose_name_plural = "Mensajes"
        ordering = ["creado_en", "id"]
        indexes = [
            models.Index(fields=["conversacion", "creado_en"]),
            models.Index(fields=["organizacion", "external_message_id"]),
        ]
        constraints = [
            # Un reintento del proveedor no puede duplicar el mismo mensaje entrante en un canal.
            models.UniqueConstraint(
                fields=["canal", "external_message_id"],
                condition=models.Q(direccion="entrante") & ~models.Q(external_message_id=""),
                name="uniq_msg_entrante_canal_extid",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.canal_id is None and self.conversacion_id:
            self.canal_id = self.conversacion.canal_id
            if (uf := kwargs.get("update_fields")) is not None:
                kwargs["update_fields"] = {*uf, "canal"}
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Msg #{self.id} [{self.direccion}] Conv #{self.conversacion_id}"


class InternalNote(models.Model):
    """Nota interna visible solo para el equipo con soporte de @menciones."""

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="notas_internas"
    )
    conversacion = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="notas_internas"
    )
    autor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="notas_internas_creadas",
    )
    contenido = models.TextField()
    menciones = models.ManyToManyField(
        User, blank=True, related_name="menciones_en_notas"
    )
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Nota Interna"
        verbose_name_plural = "Notas Internas"
        ordering = ["creado_en", "id"]

    def __str__(self) -> str:
        return f"Nota #{self.id} Conv #{self.conversacion_id}"


class QuickReply(models.Model):
    """Respuesta rápida reutilizable por el equipo (invocable con /atajo)."""

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="respuestas_rapidas"
    )
    atajo = models.CharField(max_length=50)
    titulo = models.CharField(max_length=120)
    contenido = models.TextField()
    categoria = models.CharField(max_length=60, blank=True, default="")
    departamento = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="respuestas_rapidas",
    )
    creado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="respuestas_rapidas_creadas",
    )
    activo = models.BooleanField(default=True)
    usos_count = models.PositiveIntegerField(default=0)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Respuesta Rápida"
        verbose_name_plural = "Respuestas Rápidas"
        unique_together = [("organizacion", "atajo")]
        ordering = ["atajo", "titulo"]

    def save(self, *args, **kwargs):
        self.atajo = self.atajo.strip().lstrip("/").lower()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"/{self.atajo} — {self.titulo}"
