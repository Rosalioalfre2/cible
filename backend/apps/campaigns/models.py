from django.db import models

from apps.channels.models import Channel
from apps.contacts.models import Contact, ContactTag
from apps.core.models import Organization
from apps.core.tenancy import OrgScopedManager
from apps.inbox.models import Conversation


class CampaignSettings(models.Model):
    """Límites anti-ban configurables en BD (uno por organización)."""

    organizacion = models.OneToOneField(
        Organization, on_delete=models.CASCADE, related_name="config_campanas"
    )
    mensajes_por_minuto = models.PositiveIntegerField(default=20)
    max_reintentos = models.PositiveSmallIntegerField(default=3)
    reintento_minutos = models.PositiveIntegerField(default=5)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Configuración de Campañas"
        verbose_name_plural = "Configuración de Campañas"


class Template(models.Model):
    """Plantilla de mensaje de WhatsApp sincronizada desde Meta."""

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="plantillas_meta"
    )
    canal = models.ForeignKey(Channel, on_delete=models.CASCADE, related_name="plantillas")
    nombre = models.CharField(max_length=120)
    idioma = models.CharField(max_length=16, default="es")
    categoria = models.CharField(max_length=32, blank=True, default="")
    estado = models.CharField(max_length=24, blank=True, default="", db_index=True)
    cuerpo = models.TextField(blank=True, default="")
    componentes = models.JSONField(default=list, blank=True)
    meta_id = models.CharField(max_length=64, blank=True, default="")
    sincronizada_en = models.DateTimeField(null=True, blank=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Plantilla Meta"
        verbose_name_plural = "Plantillas Meta"
        unique_together = [("canal", "nombre", "idioma")]
        ordering = ["nombre", "idioma"]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.idioma})"


class Campaign(models.Model):
    """Campaña informativa segmentada por etiquetas, enviada con cola anti-ban."""

    class Estado(models.TextChoices):
        BORRADOR = "borrador", "Borrador"
        PROGRAMADA = "programada", "Programada"
        EN_CURSO = "en_curso", "En curso"
        PAUSADA = "pausada", "Pausada"
        COMPLETADA = "completada", "Completada"
        CANCELADA = "cancelada", "Cancelada"

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="campanas"
    )
    nombre = models.CharField(max_length=160)
    canal = models.ForeignKey(Channel, on_delete=models.PROTECT, related_name="campanas")
    plantilla = models.ForeignKey(
        Template, on_delete=models.PROTECT, null=True, blank=True, related_name="campanas"
    )
    mensaje = models.TextField(blank=True, default="")
    etiquetas = models.ManyToManyField(ContactTag, blank=True, related_name="campanas")
    etiquetas_excluir = models.ManyToManyField(
        ContactTag, blank=True, related_name="campanas_excluidas"
    )
    # A/B: variante B con su plantilla; porcentaje_b del público la recibe (determinista por contacto).
    plantilla_b = models.ForeignKey(
        Template, on_delete=models.PROTECT, null=True, blank=True, related_name="campanas_b"
    )
    porcentaje_b = models.PositiveSmallIntegerField(default=50)
    # Si se define, cada contacto recibe a esta hora local (su zona o la de la organización).
    hora_envio_local = models.TimeField(null=True, blank=True)
    estado = models.CharField(
        max_length=16, choices=Estado.choices, default=Estado.BORRADOR, db_index=True
    )
    programada_en = models.DateTimeField(null=True, blank=True, db_index=True)
    iniciada_en = models.DateTimeField(null=True, blank=True)
    finalizada_en = models.DateTimeField(null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Campaña"
        verbose_name_plural = "Campañas"
        ordering = ["-creado_en", "-id"]


class CampaignRecipient(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        ENVIADO = "enviado", "Enviado"
        FALLIDO = "fallido", "Fallido"
        OMITIDO = "omitido", "Omitido"

    campana = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="destinatarios")
    contacto = models.ForeignKey(Contact, on_delete=models.CASCADE, related_name="envios_campana")
    estado = models.CharField(
        max_length=12, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True
    )
    intentos = models.PositiveSmallIntegerField(default=0)
    proximo_intento_en = models.DateTimeField(null=True, blank=True)
    enviado_en = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True, default="")
    variante = models.CharField(max_length=1, default="A")
    external_message_id = models.CharField(max_length=160, blank=True, default="", db_index=True)
    # Último estado de entrega reportado por el webhook: entregado | leido | fallido.
    entrega = models.CharField(max_length=12, blank=True, default="")

    objects = OrgScopedManager(org_field="campana__organizacion_id")

    class Meta:
        unique_together = [("campana", "contacto")]
        ordering = ["id"]


class ZonaHorariaRegla(models.Model):
    """Regla país → zona horaria IANA para programar envíos a la hora local del contacto."""

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="reglas_zona_horaria"
    )
    pais = models.CharField(max_length=100)
    zona_horaria = models.CharField(max_length=64)

    objects = OrgScopedManager()

    class Meta:
        unique_together = [("organizacion", "pais")]
        ordering = ["pais"]


class Sequence(models.Model):
    """Secuencia programada (Drip): pasos con espera en horas desde el paso anterior."""

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="secuencias"
    )
    nombre = models.CharField(max_length=160)
    canal = models.ForeignKey(Channel, on_delete=models.PROTECT, related_name="secuencias")
    activa = models.BooleanField(default=True)

    objects = OrgScopedManager()

    class Meta:
        unique_together = [("organizacion", "nombre")]
        ordering = ["nombre"]


class SequenceStep(models.Model):
    secuencia = models.ForeignKey(Sequence, on_delete=models.CASCADE, related_name="pasos")
    orden = models.PositiveSmallIntegerField()
    espera_horas = models.PositiveIntegerField(default=24)
    plantilla = models.ForeignKey(Template, on_delete=models.PROTECT, null=True, blank=True)
    mensaje = models.TextField(blank=True, default="")

    objects = OrgScopedManager(org_field="secuencia__organizacion_id")

    class Meta:
        unique_together = [("secuencia", "orden")]
        ordering = ["orden"]


class SequenceEnrollment(models.Model):
    class Estado(models.TextChoices):
        ACTIVA = "activa", "Activa"
        COMPLETADA = "completada", "Completada"
        DETENIDA = "detenida", "Detenida (opt-out)"

    secuencia = models.ForeignKey(Sequence, on_delete=models.CASCADE, related_name="inscripciones")
    contacto = models.ForeignKey(Contact, on_delete=models.CASCADE, related_name="secuencias")
    paso_actual = models.PositiveSmallIntegerField(default=0)
    proximo_envio_en = models.DateTimeField(db_index=True)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.ACTIVA)

    objects = OrgScopedManager(org_field="secuencia__organizacion_id")

    class Meta:
        unique_together = [("secuencia", "contacto")]


class TipoEncuesta(models.TextChoices):
    CSAT = "csat", "CSAT (1–5)"
    NPS = "nps", "NPS (0–10)"


class CsatResponse(models.Model):
    """Respuesta de encuesta (CSAT 1–5 o NPS 0–10) asociada a una conversación del inbox."""

    organizacion = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="csat")
    conversacion = models.OneToOneField(
        Conversation, on_delete=models.CASCADE, related_name="csat"
    )
    tipo = models.CharField(max_length=4, choices=TipoEncuesta.choices, default=TipoEncuesta.CSAT)
    puntaje = models.PositiveSmallIntegerField()
    comentario = models.CharField(max_length=500, blank=True, default="")
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()


TEXTO_CSAT = "¿Cómo calificas la atención recibida? Responde con un número del 1 (muy mala) al 5 (excelente)."
TEXTO_NPS = "¿Qué tan probable es que nos recomiendes? Responde con un número del 0 (nada probable) al 10 (muy probable)."


class CsatSettings(models.Model):
    """Encuesta CSAT automática al cerrar una conversación (una por organización)."""

    organizacion = models.OneToOneField(
        Organization, on_delete=models.CASCADE, related_name="config_csat"
    )
    activa = models.BooleanField(default=False)
    tipo = models.CharField(max_length=4, choices=TipoEncuesta.choices, default=TipoEncuesta.CSAT)
    texto = models.TextField(default=TEXTO_CSAT)
    # Para WhatsApp fuera de la ventana de 24 h se usa una plantilla aprobada.
    plantilla = models.ForeignKey(
        Template, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    horas_vigencia = models.PositiveSmallIntegerField(default=48)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Configuración de Encuesta CSAT"
        verbose_name_plural = "Configuración de Encuesta CSAT"


class CsatSurvey(models.Model):
    """Encuesta enviada; espera la respuesta entrante del contacto (1–5)."""

    class Estado(models.TextChoices):
        ENVIADA = "enviada", "Enviada"
        RESPONDIDA = "respondida", "Respondida"
        FALLIDA = "fallida", "Fallida"

    organizacion = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="+")
    conversacion = models.OneToOneField(
        Conversation, on_delete=models.CASCADE, related_name="csat_encuesta"
    )
    tipo = models.CharField(max_length=4, choices=TipoEncuesta.choices, default=TipoEncuesta.CSAT)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.ENVIADA)
    enviada_en = models.DateTimeField(auto_now_add=True)
    vence_en = models.DateTimeField()
    error = models.CharField(max_length=300, blank=True, default="")

    objects = OrgScopedManager()
