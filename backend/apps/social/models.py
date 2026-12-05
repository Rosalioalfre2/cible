from django.conf import settings
from django.db import models

from apps.channels.models import Channel
from apps.core.models import Organization
from apps.core.storage import org_social_attachment_upload_to
from apps.core.tenancy import OrgScopedManager

TIPOS_SOCIALES = [Channel.TipoCanal.INSTAGRAM, Channel.TipoCanal.MESSENGER]


class Comment(models.Model):
    """Comentario de una publicación de Facebook (canal Messenger/Página) o Instagram."""

    class Estado(models.TextChoices):
        VISIBLE = "visible", "Visible"
        OCULTO = "oculto", "Oculto"
        ELIMINADO = "eliminado", "Eliminado"

    organizacion = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="comentarios")
    canal = models.ForeignKey(Channel, on_delete=models.CASCADE, related_name="comentarios")
    external_id = models.CharField(max_length=160)
    post_external_id = models.CharField(max_length=160, blank=True, default="")
    parent_external_id = models.CharField(max_length=160, blank=True, default="")
    autor_external_id = models.CharField(max_length=160, blank=True, default="", db_index=True)
    autor_nombre = models.CharField(max_length=160, blank=True, default="")
    texto = models.TextField(blank=True, default="")
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.VISIBLE, db_index=True)
    respuesta_texto = models.TextField(blank=True, default="")
    respondido_en = models.DateTimeField(null=True, blank=True)
    dm_enviado_en = models.DateTimeField(null=True, blank=True)
    regla = models.ForeignKey(
        "CommentRule", on_delete=models.SET_NULL, null=True, blank=True, related_name="comentarios"
    )
    comentado_en = models.DateTimeField(null=True, blank=True)
    recibido_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Comentario"
        verbose_name_plural = "Comentarios"
        ordering = ["-comentado_en", "-id"]
        constraints = [models.UniqueConstraint(fields=["canal", "external_id"], name="uniq_comentario_canal")]

    def __str__(self) -> str:
        return f"{self.autor_nombre}: {self.texto[:40]}"


class CommentRule(models.Model):
    """Regla configurable: respuesta automática, ocultar y/o Comment-to-DM."""

    class Accion(models.TextChoices):
        NINGUNA = "ninguna", "Ninguna"
        RESPONDER = "responder", "Responder en el comentario"
        OCULTAR = "ocultar", "Ocultar comentario"

    organizacion = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="reglas_comentario")
    canal = models.ForeignKey(
        Channel, on_delete=models.CASCADE, null=True, blank=True, related_name="reglas_comentario",
        help_text="Vacío = aplica a todos los canales sociales.",
    )
    nombre = models.CharField(max_length=120)
    activa = models.BooleanField(default=True)
    prioridad = models.PositiveSmallIntegerField(default=100)
    palabras_clave = models.JSONField(default=list, blank=True, help_text="Vacío = todos los comentarios.")
    accion = models.CharField(max_length=12, choices=Accion.choices, default=Accion.RESPONDER)
    respuesta_texto = models.TextField(blank=True, default="")
    enviar_dm = models.BooleanField(default=False)
    dm_texto = models.TextField(blank=True, default="")
    cooldown_horas = models.PositiveSmallIntegerField(
        default=24, help_text="Máximo una acción automática por autor y regla en este lapso."
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Regla de comentarios"
        verbose_name_plural = "Reglas de comentarios"
        ordering = ["prioridad", "id"]

    def __str__(self) -> str:
        return self.nombre


class ScheduledPost(models.Model):
    """Publicación programada en el calendario de contenido de un canal social."""

    class Estado(models.TextChoices):
        BORRADOR = "borrador", "Borrador"
        PROGRAMADA = "programada", "Programada"
        PUBLICANDO = "publicando", "Publicando"
        PUBLICADA = "publicada", "Publicada"
        FALLIDA = "fallida", "Fallida"
        CANCELADA = "cancelada", "Cancelada"

    organizacion = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="publicaciones")
    canal = models.ForeignKey(Channel, on_delete=models.CASCADE, related_name="publicaciones")
    texto = models.TextField(blank=True, default="")
    adjunto = models.FileField(upload_to=org_social_attachment_upload_to, blank=True, null=True)
    adjunto_tipo = models.CharField(max_length=8, blank=True, default="")  # image | video
    programada_en = models.DateTimeField(null=True, blank=True, db_index=True)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.BORRADOR, db_index=True)
    intentos = models.PositiveSmallIntegerField(default=0)
    max_intentos = models.PositiveSmallIntegerField(default=3)
    ultimo_error = models.TextField(blank=True, default="")
    external_post_id = models.CharField(max_length=160, blank=True, default="")
    publicada_en = models.DateTimeField(null=True, blank=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    creado_en = models.DateTimeField(auto_now_add=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Publicación programada"
        verbose_name_plural = "Publicaciones programadas"
        ordering = ["programada_en", "id"]
