from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.channels.email import extract_template_variables
from apps.channels.models import (
    Channel,
    EmailAccount,
    EmailTemplate,
    OutboundCapture,
    WebhookEventLog,
)
from apps.core.models import Department


class ChannelSerializer(serializers.ModelSerializer):
    departamento_default_nombre = serializers.CharField(
        source="departamento_default.nombre", read_only=True, default=None
    )
    # Credenciales: solo escritura al guardar, nunca se exponen en texto plano
    access_token = serializers.CharField(write_only=True, required=False, allow_blank=True)
    app_secret = serializers.CharField(write_only=True, required=False, allow_blank=True)
    verify_token = serializers.CharField(write_only=True, required=False, allow_blank=True)
    extra_credentials = serializers.DictField(write_only=True, required=False, allow_null=True)

    # Representación enmascarada segura de solo lectura
    access_token_masked = serializers.SerializerMethodField()
    app_secret_masked = serializers.SerializerMethodField()
    verify_token_masked = serializers.SerializerMethodField()
    tiene_access_token = serializers.SerializerMethodField()
    tiene_app_secret = serializers.SerializerMethodField()
    tiene_verify_token = serializers.SerializerMethodField()
    webhook_url = serializers.SerializerMethodField()

    class Meta:
        model = Channel
        fields = [
            "id",
            "nombre",
            "tipo",
            "estado",
            "activo",
            "departamento_default",
            "departamento_default_nombre",
            "external_id",
            "waba_id",
            "numero_telefono",
            "nombre_cuenta",
            "api_base_url",
            "access_token",
            "app_secret",
            "verify_token",
            "extra_credentials",
            "access_token_masked",
            "app_secret_masked",
            "verify_token_masked",
            "tiene_access_token",
            "tiene_app_secret",
            "tiene_verify_token",
            "configuracion",
            "mensaje_bienvenida",
            "mensaje_fuera_horario",
            "horario_atencion",
            "webhook_public_token",
            "webhook_url",
            "ultimo_webhook_en",
            "ultimo_error",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = [
            "webhook_public_token",
            "ultimo_webhook_en",
            "ultimo_error",
            "creado_en",
            "actualizado_en",
        ]

    @extend_schema_field(serializers.CharField())
    def get_access_token_masked(self, obj: Channel) -> str:
        return obj.access_token_masked

    @extend_schema_field(serializers.CharField())
    def get_app_secret_masked(self, obj: Channel) -> str:
        return obj.app_secret_masked

    @extend_schema_field(serializers.CharField())
    def get_verify_token_masked(self, obj: Channel) -> str:
        return obj.verify_token_masked

    @extend_schema_field(serializers.BooleanField())
    def get_tiene_access_token(self, obj: Channel) -> bool:
        return bool(obj._access_token_enc)

    @extend_schema_field(serializers.BooleanField())
    def get_tiene_app_secret(self, obj: Channel) -> bool:
        return bool(obj._app_secret_enc)

    @extend_schema_field(serializers.BooleanField())
    def get_tiene_verify_token(self, obj: Channel) -> bool:
        return bool(obj._verify_token_enc)

    @extend_schema_field(serializers.CharField())
    def get_webhook_url(self, obj: Channel) -> str:
        if obj.tipo == Channel.TipoCanal.WHATSAPP_QR:
            path = f"/api/channels/webhooks/evolution/{obj.webhook_public_token}/"
        elif obj.tipo == Channel.TipoCanal.WEBCHAT:
            path = f"/api/channels/webhooks/webchat/{obj.webhook_public_token}/mensaje/"
        elif obj.tipo == Channel.TipoCanal.TELEGRAM:
            path = f"/api/channels/webhooks/telegram/{obj.webhook_public_token}/"
        elif obj.tipo == Channel.TipoCanal.EMAIL:
            path = f"/api/channels/webhooks/email/{obj.webhook_public_token}/"
        else:
            path = f"/api/channels/webhooks/meta/{obj.webhook_public_token}/"
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path

    def validate_departamento_default(self, value: Department | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "El departamento seleccionado no pertenece a tu organización."
                )
        return value

    def validate(self, attrs: dict) -> dict:
        tipo = attrs.get("tipo", self.instance.tipo if self.instance else "")
        api_base_url = attrs.get(
            "api_base_url", self.instance.api_base_url if self.instance else ""
        )
        incoming_token = attrs.get("access_token")
        has_token = bool(incoming_token) or bool(
            self.instance and self.instance._access_token_enc
        )
        uses_shared_evo = tipo == Channel.TipoCanal.WHATSAPP_QR and (
            not (api_base_url or "").strip() or not has_token
        )

        if uses_shared_evo and "external_id" in attrs:
            req_ext = (attrs.get("external_id") or "").strip()
            if self.instance is None:
                if req_ext:
                    raise serializers.ValidationError(
                        {
                            "external_id": (
                                "En el servidor Evolution compartido el identificador de instancia "
                                "se genera automáticamente por organización."
                            )
                        }
                    )
            else:
                expected = self.instance.shared_evolution_instance_name
                if req_ext and req_ext not in (self.instance.external_id, expected):
                    raise serializers.ValidationError(
                        {
                            "external_id": (
                                "No puedes modificar el identificador de instancia en el servidor "
                                "Evolution compartido."
                            )
                        }
                    )

        ext_id = (
            attrs.get("external_id", self.instance.external_id if self.instance else "") or ""
        ).strip()
        if ext_id and tipo:
            qs = Channel.objects.unscoped().filter(tipo=tipo, external_id=ext_id)
            if self.instance is not None:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    {
                        "external_id": (
                            "Ya existe un canal configurado con este identificador externo."
                        )
                    }
                )
        return attrs

    def create(self, validated_data: dict) -> Channel:
        access_token = validated_data.pop("access_token", None)
        app_secret = validated_data.pop("app_secret", None)
        verify_token = validated_data.pop("verify_token", None)
        extra_credentials = validated_data.pop("extra_credentials", None)

        channel = Channel(**validated_data)
        if access_token is not None:
            channel.access_token = access_token
        if app_secret is not None:
            channel.app_secret = app_secret
        if verify_token is not None:
            channel.verify_token = verify_token
        if extra_credentials is not None:
            channel.extra_credentials = extra_credentials
        if channel.tipo == Channel.TipoCanal.WEBCHAT and channel.estado == Channel.EstadoConexion.DESCONECTADO:
            channel.estado = Channel.EstadoConexion.CONECTADO
        channel.save()
        if channel.uses_shared_evolution and not channel.external_id:
            channel.external_id = channel.shared_evolution_instance_name
            channel.save(update_fields=["external_id"])
        return channel

    def update(self, instance: Channel, validated_data: dict) -> Channel:
        access_token = validated_data.pop("access_token", None)
        app_secret = validated_data.pop("app_secret", None)
        verify_token = validated_data.pop("verify_token", None)
        extra_credentials = validated_data.pop("extra_credentials", None)

        for attr, val in validated_data.items():
            setattr(instance, attr, val)

        # Solo sobreescribir secretos si el cliente envió un valor no vacío
        if access_token:
            instance.access_token = access_token
        if app_secret:
            instance.app_secret = app_secret
        if verify_token:
            instance.verify_token = verify_token
        if extra_credentials is not None:
            instance.extra_credentials = extra_credentials

        instance.save()
        return instance


class OutboundCaptureSerializer(serializers.ModelSerializer):
    canal_nombre = serializers.CharField(source="canal.nombre", read_only=True)
    canal_tipo = serializers.CharField(source="canal.tipo", read_only=True)

    class Meta:
        model = OutboundCapture
        fields = [
            "id",
            "canal",
            "canal_nombre",
            "canal_tipo",
            "modo",
            "destinatario",
            "tipo_mensaje",
            "endpoint_url",
            "payload",
            "respuesta_simulada",
            "external_message_id",
            "estado",
            "error",
            "conversacion_id_ref",
            "mensaje_id_ref",
            "creado_en",
        ]


class WebhookEventLogSerializer(serializers.ModelSerializer):
    canal_nombre = serializers.CharField(source="canal.nombre", read_only=True, default=None)

    class Meta:
        model = WebhookEventLog
        fields = [
            "id",
            "canal",
            "canal_nombre",
            "proveedor",
            "evento_externo_id",
            "tipo_evento",
            "firma_valida",
            "procesado",
            "error",
            "headers_resumen",
            "payload",
            "recibido_en",
        ]


class ChannelTestResponseSerializer(serializers.Serializer):
    ok = serializers.BooleanField()
    modo = serializers.CharField()
    estado = serializers.CharField()
    detalle = serializers.CharField()
    datos = serializers.DictField(required=False)


class EvolutionQRResponseSerializer(serializers.Serializer):
    captured = serializers.BooleanField()
    mode = serializers.CharField()
    instance = serializers.CharField()
    pairing_code = serializers.CharField(allow_blank=True)
    qr_data_url = serializers.CharField(allow_blank=True)
    estado = serializers.CharField()


class WebchatInboundSerializer(serializers.Serializer):
    session_id = serializers.CharField(max_length=120)
    nombre = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    contenido = serializers.CharField(max_length=4000)
    metadata = serializers.DictField(required=False, default=dict)


class EmailAccountSerializer(serializers.ModelSerializer):
    canal = serializers.PrimaryKeyRelatedField(
        queryset=Channel.objects.all(), required=False, allow_null=True
    )
    canal_nombre = serializers.CharField(source="canal.nombre", read_only=True)
    nombre_canal = serializers.CharField(write_only=True, required=False, allow_blank=True)
    departamento_default = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(),
        required=False,
        allow_null=True,
        write_only=True,
    )
    departamento_default_id = serializers.IntegerField(
        source="canal.departamento_default_id", read_only=True, default=None
    )
    departamento_default_nombre = serializers.CharField(
        source="canal.departamento_default.nombre", read_only=True, default=None
    )

    # Credenciales: estrictamente solo escritura, nunca en texto plano en OpenAPI
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    oauth_client_secret = serializers.CharField(write_only=True, required=False, allow_blank=True)
    oauth_access_token = serializers.CharField(write_only=True, required=False, allow_blank=True)
    oauth_refresh_token = serializers.CharField(write_only=True, required=False, allow_blank=True)

    # Indicadores seguros de solo lectura
    password_masked = serializers.SerializerMethodField()
    oauth_client_secret_masked = serializers.SerializerMethodField()
    tiene_password = serializers.SerializerMethodField()
    tiene_oauth_client_secret = serializers.SerializerMethodField()
    tiene_oauth_tokens = serializers.SerializerMethodField()
    webhook_url = serializers.SerializerMethodField()
    enviados_hoy = serializers.SerializerMethodField()

    class Meta:
        model = EmailAccount
        fields = [
            "id",
            "canal",
            "canal_nombre",
            "nombre_canal",
            "departamento_default",
            "departamento_default_id",
            "departamento_default_nombre",
            "proveedor",
            "direccion_correo",
            "nombre_remitente",
            "imap_host",
            "imap_port",
            "imap_use_ssl",
            "smtp_host",
            "smtp_port",
            "smtp_use_tls",
            "smtp_use_ssl",
            "usuario",
            "password",
            "password_masked",
            "tiene_password",
            "oauth_client_id",
            "oauth_client_secret",
            "oauth_client_secret_masked",
            "tiene_oauth_client_secret",
            "oauth_access_token",
            "oauth_refresh_token",
            "tiene_oauth_tokens",
            "oauth_token_expires_at",
            "oauth_scopes",
            "oauth_tenant_id",
            "carpeta",
            "last_uid",
            "limite_diario",
            "enviados_hoy",
            "firma_texto",
            "firma_html",
            "estado",
            "activo",
            "ultimo_sync_en",
            "ultimo_error",
            "webhook_url",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = [
            "oauth_token_expires_at",
            "last_uid",
            "estado",
            "ultimo_sync_en",
            "ultimo_error",
            "creado_en",
            "actualizado_en",
        ]

    @extend_schema_field(serializers.CharField())
    def get_password_masked(self, obj: EmailAccount) -> str:
        return obj.password_masked

    @extend_schema_field(serializers.CharField())
    def get_oauth_client_secret_masked(self, obj: EmailAccount) -> str:
        return obj.oauth_client_secret_masked

    @extend_schema_field(serializers.BooleanField())
    def get_tiene_password(self, obj: EmailAccount) -> bool:
        return bool(obj._password_enc)

    @extend_schema_field(serializers.BooleanField())
    def get_tiene_oauth_client_secret(self, obj: EmailAccount) -> bool:
        return bool(obj._oauth_client_secret_enc)

    @extend_schema_field(serializers.BooleanField())
    def get_tiene_oauth_tokens(self, obj: EmailAccount) -> bool:
        return bool(obj._oauth_access_token_enc)

    @extend_schema_field(serializers.CharField())
    def get_webhook_url(self, obj: EmailAccount) -> str:
        path = f"/api/channels/webhooks/email/{obj.canal.webhook_public_token}/"
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path

    @extend_schema_field(serializers.IntegerField())
    def get_enviados_hoy(self, obj: EmailAccount) -> int:
        from apps.channels.email import _count_today_sent

        return _count_today_sent(obj.canal)

    def validate_canal(self, value: Channel | None):
        request = self.context.get("request")
        if value:
            if request and request.user.organizacion_id and value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El canal seleccionado no pertenece a tu organización.")
            if value.tipo != Channel.TipoCanal.EMAIL:
                raise serializers.ValidationError("El canal vinculado debe ser de tipo email.")
        return value

    def validate_departamento_default(self, value: Department | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El departamento no pertenece a tu organización.")
        return value

    def create(self, validated_data: dict) -> EmailAccount:
        password = validated_data.pop("password", None)
        oauth_client_secret = validated_data.pop("oauth_client_secret", None)
        oauth_access_token = validated_data.pop("oauth_access_token", None)
        oauth_refresh_token = validated_data.pop("oauth_refresh_token", None)
        nombre_canal = (validated_data.pop("nombre_canal", "") or "").strip()
        departamento_default = validated_data.pop("departamento_default", None)
        canal = validated_data.pop("canal", None)
        organizacion = validated_data.pop("organizacion")

        if canal is None:
            correo = validated_data["direccion_correo"].strip().lower()
            canal = Channel.objects.create(
                organizacion=organizacion,
                nombre=nombre_canal or f"Correo {correo}",
                tipo=Channel.TipoCanal.EMAIL,
                departamento_default=departamento_default,
                external_id=correo,
                nombre_cuenta=correo,
                activo=validated_data.get("activo", True),
            )

        account = EmailAccount(organizacion=organizacion, canal=canal, **validated_data)
        if password:
            account.password = password
        if oauth_client_secret:
            account.oauth_client_secret = oauth_client_secret
        if oauth_access_token:
            account.oauth_access_token = oauth_access_token
        if oauth_refresh_token:
            account.oauth_refresh_token = oauth_refresh_token
        account.save()
        return account

    def update(self, instance: EmailAccount, validated_data: dict) -> EmailAccount:
        password = validated_data.pop("password", None)
        oauth_client_secret = validated_data.pop("oauth_client_secret", None)
        oauth_access_token = validated_data.pop("oauth_access_token", None)
        oauth_refresh_token = validated_data.pop("oauth_refresh_token", None)
        nombre_canal = validated_data.pop("nombre_canal", None)
        departamento_default = validated_data.pop("departamento_default", serializers.empty)
        validated_data.pop("canal", None)
        validated_data.pop("organizacion", None)

        for attr, val in validated_data.items():
            setattr(instance, attr, val)

        if password:
            instance.password = password
        if oauth_client_secret:
            instance.oauth_client_secret = oauth_client_secret
        if oauth_access_token:
            instance.oauth_access_token = oauth_access_token
        if oauth_refresh_token:
            instance.oauth_refresh_token = oauth_refresh_token

        instance.save()

        # Sincronizar metadatos visibles del Channel asociado
        ch = instance.canal
        ch_fields: list[str] = []
        if nombre_canal is not None and nombre_canal.strip():
            ch.nombre = nombre_canal.strip()
            ch_fields.append("nombre")
        if departamento_default is not serializers.empty:
            ch.departamento_default = departamento_default
            ch_fields.append("departamento_default")
        if "activo" in validated_data:
            ch.activo = instance.activo
            ch_fields.append("activo")
        if "direccion_correo" in validated_data:
            ch.external_id = instance.direccion_correo.strip().lower()
            ch.nombre_cuenta = ch.external_id
            ch_fields.extend(["external_id", "nombre_cuenta"])
        if ch_fields:
            ch_fields.append("actualizado_en")
            ch.save(update_fields=ch_fields)

        return instance


class EmailTemplateSerializer(serializers.ModelSerializer):
    departamento_nombre = serializers.CharField(
        source="departamento.nombre", read_only=True, default=None
    )

    class Meta:
        model = EmailTemplate
        fields = [
            "id",
            "nombre",
            "asunto",
            "cuerpo_texto",
            "cuerpo_html",
            "firma_area",
            "departamento",
            "departamento_nombre",
            "variables",
            "activo",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["creado_en", "actualizado_en"]

    def validate_departamento(self, value: Department | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El departamento no pertenece a tu organización.")
        return value

    def _auto_variables(self, attrs: dict, instance: EmailTemplate | None = None) -> list[str]:
        combined = "\n".join(
            [
                attrs.get("asunto", instance.asunto if instance else ""),
                attrs.get("cuerpo_texto", instance.cuerpo_texto if instance else ""),
                attrs.get("cuerpo_html", instance.cuerpo_html if instance else ""),
                attrs.get("firma_area", instance.firma_area if instance else ""),
            ]
        )
        return extract_template_variables(combined)

    def create(self, validated_data: dict) -> EmailTemplate:
        if not validated_data.get("variables"):
            validated_data["variables"] = self._auto_variables(validated_data)
        return super().create(validated_data)

    def update(self, instance: EmailTemplate, validated_data: dict) -> EmailTemplate:
        if "variables" not in validated_data or not validated_data["variables"]:
            validated_data["variables"] = self._auto_variables(validated_data, instance)
        return super().update(instance, validated_data)


class EmailOAuthStartRequestSerializer(serializers.Serializer):
    redirect_uri = serializers.URLField(required=False, allow_blank=True, default="")


class EmailOAuthStartResponseSerializer(serializers.Serializer):
    authorization_url = serializers.URLField()
    state = serializers.CharField()
    scopes = serializers.CharField()
    expires_at = serializers.CharField()


class EmailOAuthCallbackRequestSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=1024)
    state = serializers.CharField(max_length=256)
    redirect_uri = serializers.URLField(required=False, allow_blank=True, default="")


class EmailOAuthCallbackResponseSerializer(serializers.Serializer):
    ok = serializers.BooleanField()
    estado = serializers.CharField()
    modo = serializers.CharField()
    oauth_token_expires_at = serializers.CharField()


class EmailSyncResponseSerializer(serializers.Serializer):
    ok = serializers.BooleanField()
    ingested = serializers.IntegerField(default=0)
    duplicates = serializers.IntegerField(default=0)
    ignored = serializers.IntegerField(default=0)
    errors = serializers.IntegerField(default=0)
    last_uid = serializers.IntegerField(required=False)
    captured = serializers.BooleanField(required=False)
    error = serializers.CharField(required=False, allow_blank=True)


class EmailTemplateRenderRequestSerializer(serializers.Serializer):
    conversacion_id = serializers.IntegerField(required=False, allow_null=True)
    variables = serializers.DictField(child=serializers.CharField(), required=False, default=dict)


class EmailTemplateRenderResponseSerializer(serializers.Serializer):
    asunto = serializers.CharField()
    cuerpo_texto = serializers.CharField()
    cuerpo_html = serializers.CharField()
    firma_area = serializers.CharField()


class TelegramWebhookRegisterResponseSerializer(serializers.Serializer):
    ok = serializers.BooleanField()
    captured = serializers.BooleanField(required=False)
    mode = serializers.CharField(required=False)
    webhook_url = serializers.CharField(required=False)
    description = serializers.CharField(required=False, allow_blank=True)


class UnsubscribeResponseSerializer(serializers.Serializer):
    ok = serializers.BooleanField()
    correo = serializers.EmailField()
    habeas_data_estado = serializers.CharField()
    detail = serializers.CharField()
