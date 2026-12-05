from django.utils import timezone
from rest_framework import serializers

from apps.channels.models import Channel
from apps.channels.validators import validate_safe_media_upload
from apps.social.models import TIPOS_SOCIALES, Comment, CommentRule, ScheduledPost

EDITABLES = {ScheduledPost.Estado.BORRADOR, ScheduledPost.Estado.PROGRAMADA, ScheduledPost.Estado.FALLIDA}


def _canal_social(serializer, canal: Channel | None) -> Channel | None:
    if canal is None:
        return None
    org = serializer.context["request"].user.organizacion_id
    if canal.organizacion_id != org or canal.tipo not in TIPOS_SOCIALES:
        raise serializers.ValidationError("Elige un canal de Facebook o Instagram de tu organización.")
    return canal


class CommentSerializer(serializers.ModelSerializer):
    canal_nombre = serializers.CharField(source="canal.nombre", read_only=True)
    canal_tipo = serializers.CharField(source="canal.tipo", read_only=True)
    regla_nombre = serializers.CharField(source="regla.nombre", read_only=True, default=None)

    class Meta:
        model = Comment
        fields = [
            "id", "canal", "canal_nombre", "canal_tipo", "external_id", "post_external_id",
            "autor_nombre", "texto", "estado", "respuesta_texto", "respondido_en", "dm_enviado_en",
            "regla", "regla_nombre", "comentado_en", "recibido_en",
        ]
        read_only_fields = fields


class CommentReplySerializer(serializers.Serializer):
    texto = serializers.CharField(max_length=2000)


class CommentRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = CommentRule
        fields = [
            "id", "canal", "nombre", "activa", "prioridad", "palabras_clave", "accion",
            "respuesta_texto", "enviar_dm", "dm_texto", "cooldown_horas", "creado_en",
        ]
        read_only_fields = ["creado_en"]

    def validate_canal(self, v):
        return _canal_social(self, v)

    def validate_palabras_clave(self, v):
        if not isinstance(v, list) or not all(isinstance(k, str) for k in v):
            raise serializers.ValidationError("Debe ser una lista de textos.")
        return [k.strip() for k in v if k.strip()][:50]

    def validate(self, a):
        g = lambda k: a.get(k, getattr(self.instance, k, None))  # noqa: E731
        if g("accion") == CommentRule.Accion.RESPONDER and not (g("respuesta_texto") or "").strip():
            raise serializers.ValidationError({"respuesta_texto": "Escribe el texto de la respuesta."})
        if g("enviar_dm") and not (g("dm_texto") or "").strip():
            raise serializers.ValidationError({"dm_texto": "Escribe el mensaje directo."})
        return a


class ScheduledPostSerializer(serializers.ModelSerializer):
    canal_nombre = serializers.CharField(source="canal.nombre", read_only=True)
    canal_tipo = serializers.CharField(source="canal.tipo", read_only=True)
    adjunto = serializers.FileField(required=False, allow_null=True, validators=[validate_safe_media_upload])

    class Meta:
        model = ScheduledPost
        fields = [
            "id", "canal", "canal_nombre", "canal_tipo", "texto", "adjunto", "adjunto_tipo",
            "programada_en", "estado", "intentos", "max_intentos", "ultimo_error",
            "external_post_id", "publicada_en", "creado_en",
        ]
        read_only_fields = [
            "adjunto_tipo", "estado", "intentos", "ultimo_error", "external_post_id", "publicada_en", "creado_en",
        ]

    def validate_canal(self, v):
        return _canal_social(self, v)

    def validate_adjunto(self, f):
        if f and not (f.content_type or "").startswith(("image/", "video/")):
            raise serializers.ValidationError("Solo se permiten imágenes o videos.")
        return f

    def validate(self, a):
        if self.instance and self.instance.estado not in EDITABLES:
            raise serializers.ValidationError("Esta publicación ya no se puede editar.")
        canal = a.get("canal") or getattr(self.instance, "canal", None)
        texto = a.get("texto", getattr(self.instance, "texto", ""))
        adj = a.get("adjunto", getattr(self.instance, "adjunto", None))
        if not (texto or "").strip() and not adj:
            raise serializers.ValidationError({"texto": "Escribe un texto o adjunta una imagen/video."})
        if canal and canal.tipo == Channel.TipoCanal.INSTAGRAM and not adj:
            raise serializers.ValidationError({"adjunto": "Instagram requiere una imagen o video."})
        fecha = a.get("programada_en", getattr(self.instance, "programada_en", None))
        if "programada_en" in a and fecha and fecha < timezone.now():
            raise serializers.ValidationError({"programada_en": "La fecha debe ser futura."})
        return a

    def _aplicar(self, validated):
        adj = validated.get("adjunto")
        if adj:
            validated["adjunto_tipo"] = "video" if adj.content_type.startswith("video/") else "image"
        elif "adjunto" in validated:
            validated["adjunto_tipo"] = ""
        return validated

    def create(self, validated):
        validated = self._aplicar(validated)
        validated["estado"] = (
            ScheduledPost.Estado.PROGRAMADA if validated.get("programada_en") else ScheduledPost.Estado.BORRADOR
        )
        return super().create(validated)

    def update(self, instance, validated):
        validated = self._aplicar(validated)
        fecha = validated.get("programada_en", instance.programada_en)
        if instance.estado == ScheduledPost.Estado.FALLIDA or "programada_en" in validated:
            validated["estado"] = ScheduledPost.Estado.PROGRAMADA if fecha else ScheduledPost.Estado.BORRADOR
            if instance.estado == ScheduledPost.Estado.FALLIDA:
                validated["intentos"], validated["ultimo_error"] = 0, ""
        return super().update(instance, validated)
