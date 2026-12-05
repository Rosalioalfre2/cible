from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.channels.models import Channel
from apps.channels.validators import validate_safe_media_upload
from apps.core.models import Department, User
from apps.core.storage import sign_inbox_attachment
from apps.inbox.models import ACDRule, Conversation, InternalNote, Message, QuickReply, SLAPolicy
from apps.inbox.services import (
    compute_sla_status,
    get_conversation_window,
    is_bot_paused,
)


class SLAPolicySerializer(serializers.ModelSerializer):
    departamento_nombre = serializers.CharField(
        source="departamento.nombre", read_only=True, default=None
    )

    class Meta:
        model = SLAPolicy
        fields = [
            "id",
            "nombre",
            "departamento",
            "departamento_nombre",
            "tipo_canal",
            "prioridad",
            "primera_respuesta_minutos",
            "resolucion_minutos",
            "alerta_porcentaje",
            "es_default",
            "activo",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["creado_en", "actualizado_en"]

    def validate_alerta_porcentaje(self, value: int) -> int:
        if not 1 <= value <= 99:
            raise serializers.ValidationError("El porcentaje de alerta debe estar entre 1 y 99.")
        return value

    def validate_departamento(self, value: Department | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "El departamento seleccionado no pertenece a tu organización."
                )
        return value


class ACDRuleSerializer(serializers.ModelSerializer):
    departamento_nombre = serializers.CharField(
        source="departamento.nombre", read_only=True, default=None
    )
    canal_nombre = serializers.CharField(source="canal.nombre", read_only=True, default=None)

    class Meta:
        model = ACDRule
        fields = [
            "id",
            "nombre",
            "departamento",
            "departamento_nombre",
            "canal",
            "canal_nombre",
            "estrategia",
            "max_conversaciones_por_asesor",
            "solo_en_servicio",
            "prioridad_orden",
            "activo",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["creado_en", "actualizado_en"]

    def validate_departamento(self, value: Department | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "El departamento seleccionado no pertenece a tu organización."
                )
        return value

    def validate_canal(self, value: Channel | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "El canal seleccionado no pertenece a tu organización."
                )
        return value


class MessageSerializer(serializers.ModelSerializer):
    autor_nombre = serializers.CharField(
        source="autor_usuario.nombre_completo", read_only=True, default=None
    )
    archivo_url = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            "id",
            "conversacion",
            "direccion",
            "tipo",
            "contenido",
            "archivo_url",
            "media_url",
            "media_mime",
            "autor_usuario",
            "autor_nombre",
            "es_bot",
            "external_message_id",
            "estado_entrega",
            "error_detalle",
            "metadata",
            "creado_en",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.URLField(allow_null=True))
    def get_archivo_url(self, obj: Message) -> str | None:
        if not obj.archivo:
            return None
        sig = sign_inbox_attachment(mensaje_id=obj.id, organizacion_id=obj.organizacion_id)
        path = f"/api/inbox/adjuntos/{obj.id}/?sig={sig}"
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path


class SendMessageRequestSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(
        choices=[
            Message.TipoMensaje.TEXT,
            Message.TipoMensaje.IMAGE,
            Message.TipoMensaje.AUDIO,
            Message.TipoMensaje.VIDEO,
            Message.TipoMensaje.DOCUMENT,
            Message.TipoMensaje.TEMPLATE,
            Message.TipoMensaje.INTERACTIVE,
            Message.TipoMensaje.COMMENT,
        ],
        default=Message.TipoMensaje.TEXT,
    )
    contenido = serializers.CharField(required=False, allow_blank=True, default="")
    archivo = serializers.FileField(required=False, allow_null=True)
    media_url = serializers.URLField(required=False, allow_blank=True, default="")
    metadata = serializers.JSONField(required=False, default=dict)
    pausar_bot = serializers.BooleanField(required=False, default=False)

    def validate_archivo(self, value):
        return validate_safe_media_upload(value)

    def validate(self, attrs: dict) -> dict:
        tipo = attrs.get("tipo", Message.TipoMensaje.TEXT)
        contenido = (attrs.get("contenido") or "").strip()
        archivo = attrs.get("archivo")
        media_url = (attrs.get("media_url") or "").strip()
        metadata = attrs.get("metadata") or {}

        if tipo == Message.TipoMensaje.TEXT and not contenido:
            raise serializers.ValidationError(
                {"contenido": ["El contenido del mensaje es obligatorio."]}
            )
        if tipo == Message.TipoMensaje.TEMPLATE and not (
            metadata.get("template_name") or contenido
        ):
            raise serializers.ValidationError(
                {"metadata": ["Debes indicar el nombre de la plantilla Meta (`template_name`)."]}
            )
        if tipo in (
            Message.TipoMensaje.IMAGE,
            Message.TipoMensaje.AUDIO,
            Message.TipoMensaje.VIDEO,
            Message.TipoMensaje.DOCUMENT,
        ) and not (archivo or media_url):
            raise serializers.ValidationError(
                {"archivo": ["Debes adjuntar un archivo o indicar media_url para mensajes multimedia."]}
            )
        return attrs


class InternalNoteSerializer(serializers.ModelSerializer):
    autor_nombre = serializers.CharField(
        source="autor.nombre_completo", read_only=True, default=None
    )
    menciones_detalle = serializers.SerializerMethodField()
    menciones_ids = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), many=True, required=False, write_only=True
    )

    class Meta:
        model = InternalNote
        fields = [
            "id",
            "conversacion",
            "autor",
            "autor_nombre",
            "contenido",
            "menciones_detalle",
            "menciones_ids",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["conversacion", "autor", "creado_en", "actualizado_en"]

    @extend_schema_field(serializers.ListField(child=serializers.DictField()))
    def get_menciones_detalle(self, obj: InternalNote) -> list[dict]:
        return [
            {
                "id": u.id,
                "email": u.email,
                "nombre_completo": u.nombre_completo or u.email,
            }
            for u in obj.menciones.all()
        ]

    def validate_menciones_ids(self, value: list[User]):
        request = self.context.get("request")
        if request and request.user.organizacion_id:
            for u in value:
                if u.organizacion_id != request.user.organizacion_id:
                    raise serializers.ValidationError(
                        "Solo puedes mencionar a usuarios de tu propia organización."
                    )
        return value


class ConversationSerializer(serializers.ModelSerializer):
    canal_nombre = serializers.CharField(source="canal.nombre", read_only=True)
    canal_tipo = serializers.CharField(source="canal.tipo", read_only=True)
    departamento_nombre = serializers.CharField(
        source="departamento.nombre", read_only=True, default=None
    )
    asignado_a_nombre = serializers.CharField(
        source="asignado_a.nombre_completo", read_only=True, default=None
    )
    ventana_24h = serializers.SerializerMethodField()
    sla_estado = serializers.SerializerMethodField()
    bot_pausado_activo = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = [
            "id",
            "canal",
            "canal_nombre",
            "canal_tipo",
            "departamento",
            "departamento_nombre",
            "asignado_a",
            "asignado_a_nombre",
            "sla_policy",
            "contacto_external_id",
            "contacto_nombre",
            "contacto_telefono",
            "contacto_avatar_url",
            "contacto_id_ref",
            "estado",
            "prioridad",
            "asunto",
            "etiquetas",
            "metadata",
            "no_leidos",
            "ultimo_mensaje_texto",
            "ultimo_mensaje_en",
            "ultima_interaccion_entrante_en",
            "bot_pausado",
            "bot_pausado_activo",
            "bot_pausado_hasta",
            "bot_pausado_motivo",
            "primera_respuesta_en",
            "resuelta_en",
            "sla_primera_respuesta_vence_en",
            "sla_resolucion_vence_en",
            "sla_incumplido",
            "ventana_24h",
            "sla_estado",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = [
            "sla_policy",
            "no_leidos",
            "ultimo_mensaje_texto",
            "ultimo_mensaje_en",
            "ultima_interaccion_entrante_en",
            "bot_pausado",
            "bot_pausado_hasta",
            "bot_pausado_motivo",
            "primera_respuesta_en",
            "resuelta_en",
            "sla_primera_respuesta_vence_en",
            "sla_resolucion_vence_en",
            "sla_incumplido",
            "creado_en",
            "actualizado_en",
        ]

    @extend_schema_field(serializers.DictField())
    def get_ventana_24h(self, obj: Conversation) -> dict:
        return get_conversation_window(obj)

    @extend_schema_field(serializers.DictField())
    def get_sla_estado(self, obj: Conversation) -> dict:
        return compute_sla_status(obj)

    @extend_schema_field(serializers.BooleanField())
    def get_bot_pausado_activo(self, obj: Conversation) -> bool:
        return is_bot_paused(obj)

    def validate_canal(self, value: Channel):
        request = self.context.get("request")
        if request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El canal no pertenece a tu organización.")
        return value

    def validate_departamento(self, value: Department | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El departamento no pertenece a tu organización.")
        return value

    def validate_asignado_a(self, value: User | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El asesor no pertenece a tu organización.")
        return value

    def validate_contacto_id_ref(self, value: int | None):
        request = self.context.get("request")
        if value is not None and request and request.user.organizacion_id:
            from apps.contacts.models import Contact

            if not Contact.objects.filter(
                pk=value, organizacion_id=request.user.organizacion_id
            ).exists():
                raise serializers.ValidationError(
                    "El contacto indicado no pertenece a tu organización."
                )
        return value


class AssignConversationSerializer(serializers.Serializer):
    usuario_id = serializers.IntegerField(required=False, allow_null=True)
    departamento_id = serializers.IntegerField(required=False, allow_null=True)
    automatico = serializers.BooleanField(required=False, default=False)


class PauseBotSerializer(serializers.Serializer):
    minutos = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=43200)
    motivo = serializers.CharField(required=False, allow_blank=True, max_length=240, default="")


class QuickReplySerializer(serializers.ModelSerializer):
    departamento_nombre = serializers.CharField(
        source="departamento.nombre", read_only=True, default=None
    )

    class Meta:
        model = QuickReply
        fields = [
            "id",
            "atajo",
            "titulo",
            "contenido",
            "categoria",
            "departamento",
            "departamento_nombre",
            "activo",
            "usos_count",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["usos_count", "creado_en", "actualizado_en"]

    def validate_atajo(self, value: str) -> str:
        clean = value.strip().lstrip("/").lower()
        if not clean:
            raise serializers.ValidationError("El atajo no puede estar vacío.")
        return clean

    def validate_departamento(self, value: Department | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El departamento no pertenece a tu organización.")
        return value


class QuickReplyRenderRequestSerializer(serializers.Serializer):
    conversacion_id = serializers.IntegerField(required=False, allow_null=True)


class InboxHealthSerializer(serializers.Serializer):
    status = serializers.CharField()
    app_env = serializers.CharField()
    outbound_mode = serializers.CharField()
    database = serializers.CharField()
    database_vendor = serializers.CharField()
    procrastinate = serializers.CharField()
    sse_backend = serializers.CharField()
