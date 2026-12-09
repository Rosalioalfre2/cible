from rest_framework import serializers

from apps.core.crypto import decrypt_secret, encrypt_secret, mask_secret

from .models import (
    FUNCIONES_IA,
    AIPrompt,
    AIProviderConfig,
    AIReport,
    AITaskRoute,
    AIUsageLog,
    ConversationSummary,
    KnowledgeDocument,
)


class AIProviderConfigSerializer(serializers.ModelSerializer):
    api_key = serializers.CharField(write_only=True, required=False, allow_blank=True)
    api_key_mascara = serializers.SerializerMethodField()
    modo_mock = serializers.BooleanField(read_only=True)

    class Meta:
        model = AIProviderConfig
        fields = [
            "id", "nombre", "tipo", "base_url", "api_key", "api_key_mascara", "modo_mock",
            "modelos", "precios", "tope_diario_usd", "tope_mensual_usd", "activo",
            "creado_en", "actualizado_en",
        ]
        read_only_fields = ["creado_en", "actualizado_en"]

    def get_api_key_mascara(self, obj) -> str:
        return mask_secret(decrypt_secret(obj.api_key_cifrada)) if obj.api_key_cifrada else ""

    def validate_nombre(self, value):
        org = self.context["request"].user.organizacion
        qs = AIProviderConfig.objects.filter(organizacion=org, nombre=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe un proveedor con ese nombre.")
        return value

    def validate(self, attrs):
        if attrs.get("tipo", getattr(self.instance, "tipo", "")) == "openai_compatible" and not (
            attrs.get("base_url") or getattr(self.instance, "base_url", "")
        ):
            raise serializers.ValidationError(
                {"base_url": "Un proveedor OpenAI-compatible requiere URL base."}
            )
        return attrs

    def _guardar_key(self, validated):
        if "api_key" in validated:
            key = validated.pop("api_key")
            validated["api_key_cifrada"] = encrypt_secret(key) if key else ""
        return validated

    def create(self, validated_data):
        return super().create(self._guardar_key(validated_data))

    def update(self, instance, validated_data):
        return super().update(instance, self._guardar_key(validated_data))


class AITaskRouteSerializer(serializers.ModelSerializer):
    funcion_nombre = serializers.SerializerMethodField()

    class Meta:
        model = AITaskRoute
        fields = [
            "id", "funcion", "funcion_nombre", "proveedor", "modelo", "fallback_proveedor",
            "fallback_modelo", "temperatura", "max_tokens", "activo",
        ]

    def get_funcion_nombre(self, obj) -> str:
        return dict(FUNCIONES_IA).get(obj.funcion, obj.funcion)

    def validate(self, attrs):
        org = self.context["request"].user.organizacion
        for campo in ("proveedor", "fallback_proveedor"):
            prov = attrs.get(campo)
            if prov and prov.organizacion_id != org.id:
                raise serializers.ValidationError({campo: "Proveedor no válido."})
        funcion = attrs.get("funcion")
        if funcion and (not self.instance or self.instance.funcion != funcion):
            if AITaskRoute.objects.filter(organizacion=org, funcion=funcion).exists():
                raise serializers.ValidationError({"funcion": "Esa función ya tiene una ruta."})
        fb = attrs.get("fallback_proveedor", getattr(self.instance, "fallback_proveedor", None))
        fbm = attrs.get("fallback_modelo", getattr(self.instance, "fallback_modelo", ""))
        if fb and not fbm:
            raise serializers.ValidationError({"fallback_modelo": "Indica el modelo de respaldo."})
        return attrs


class AIPromptSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIPrompt
        fields = ["id", "clave", "nombre", "contenido", "activo", "actualizado_en"]
        read_only_fields = ["actualizado_en"]

    def validate_clave(self, value):
        org = self.context["request"].user.organizacion
        qs = AIPrompt.objects.filter(organizacion=org, clave=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe un prompt con esa clave.")
        return value


class AIUsageLogSerializer(serializers.ModelSerializer):
    proveedor_nombre = serializers.CharField(source="proveedor.nombre", read_only=True, default="")

    class Meta:
        model = AIUsageLog
        fields = [
            "id", "funcion", "clave", "proveedor", "proveedor_nombre", "modelo",
            "tokens_entrada", "tokens_salida", "costo_usd", "exito", "es_mock", "error",
            "creado_en",
        ]


class KnowledgeDocumentSerializer(serializers.ModelSerializer):
    fragmentos_count = serializers.SerializerMethodField()

    def get_fragmentos_count(self, obj) -> int:
        n = getattr(obj, "fragmentos_count", None)
        return obj.fragmentos.count() if n is None else n

    class Meta:
        model = KnowledgeDocument
        fields = ["id", "titulo", "fuente", "contenido", "estado", "error", "fragmentos_count",
                  "creado_en", "actualizado_en"]
        read_only_fields = ["estado", "error", "creado_en", "actualizado_en"]


class SimuladorEntradaSerializer(serializers.Serializer):
    funcion = serializers.ChoiceField(choices=FUNCIONES_IA, default="simulador")
    mensaje = serializers.CharField()
    prompt_clave = serializers.SlugField(required=False, allow_blank=True)
    variables = serializers.DictField(child=serializers.CharField(), required=False)
    # Permite probar una ruta sin guardarla.
    proveedor = serializers.IntegerField(required=False)
    modelo = serializers.CharField(required=False, allow_blank=True)


class SimuladorSalidaSerializer(serializers.Serializer):
    respuesta = serializers.CharField()
    proveedor = serializers.CharField()
    modelo = serializers.CharField()
    tokens_entrada = serializers.IntegerField()
    tokens_salida = serializers.IntegerField()
    costo_usd = serializers.CharField()
    mock = serializers.BooleanField()
    fallback_usado = serializers.BooleanField()


class BuscarConocimientoSerializer(serializers.Serializer):
    consulta = serializers.CharField()
    k = serializers.IntegerField(min_value=1, max_value=20, default=4)


class ArchivoIASerializer(serializers.Serializer):
    archivo = serializers.FileField()


class AIReportSerializer(serializers.ModelSerializer):
    canal_nombre = serializers.CharField(source="canal.nombre", read_only=True)

    class Meta:
        model = AIReport
        fields = ["id", "canal", "canal_nombre", "desde", "hasta", "estado", "resumen", "temas",
                  "total_mensajes", "mensajes_negativos", "porcentaje_negativo",
                  "alerta_sentimiento", "es_mock", "costo_usd", "error", "creado_en"]
        read_only_fields = fields


class GenerarReporteSerializer(serializers.Serializer):
    canal = serializers.IntegerField()
    desde = serializers.DateField(required=False)
    hasta = serializers.DateField(required=False)


class ConversationSummarySerializer(serializers.ModelSerializer):
    creado_por_nombre = serializers.CharField(source="creado_por.nombre_completo", read_only=True,
                                              default="")

    class Meta:
        model = ConversationSummary
        fields = ["id", "conversacion", "texto", "es_mock", "creado_por_nombre", "creado_en"]
        read_only_fields = fields


class SugerenciasSerializer(serializers.Serializer):
    sugerencias = serializers.ListField(child=serializers.CharField())
    usa_conocimiento = serializers.BooleanField()
    mock = serializers.BooleanField()
