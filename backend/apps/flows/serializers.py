from rest_framework import serializers

from .graph import validar_grafo
from .models import Flow, FlowRun, FlowSettings, FlowVersion


class FlowVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = FlowVersion
        fields = ["id", "numero", "grafo", "estado", "nota", "creado_en", "publicada_en"]
        read_only_fields = ["numero", "estado", "creado_en", "publicada_en"]

    def validate_grafo(self, value):
        # Un borrador puede estar incompleto; solo exigimos estructura mínima.
        if not isinstance(value, dict) or not isinstance(value.get("nodes", []), list):
            raise serializers.ValidationError("El grafo debe incluir las listas 'nodes' y 'edges'.")
        return value


class FlowVersionResumenSerializer(serializers.ModelSerializer):
    class Meta:
        model = FlowVersion
        fields = ["id", "numero", "estado", "nota", "creado_en", "publicada_en"]


class FlowSerializer(serializers.ModelSerializer):
    version_activa_numero = serializers.IntegerField(
        source="version_activa.numero", read_only=True, default=None)
    ultima_version = serializers.SerializerMethodField()

    class Meta:
        model = Flow
        fields = ["id", "nombre", "descripcion", "activo", "version_activa",
                  "version_activa_numero", "ultima_version", "creado_en", "actualizado_en"]
        read_only_fields = ["activo", "version_activa", "creado_en", "actualizado_en"]

    def get_ultima_version(self, obj) -> int | None:
        v = obj.versiones.first()
        return v.numero if v else None

    def validate_nombre(self, value):
        org = self.context["request"].user.organizacion
        qs = Flow.objects.filter(organizacion=org, nombre=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe un flujo con ese nombre.")
        return value


class FlowRunSerializer(serializers.ModelSerializer):
    flujo_nombre = serializers.CharField(source="flow.nombre", read_only=True)
    version_numero = serializers.IntegerField(source="version.numero", read_only=True)

    class Meta:
        model = FlowRun
        fields = ["id", "flow", "flujo_nombre", "version_numero", "contacto_id", "conversacion_id",
                  "estado", "nodo_actual", "esperando", "contexto", "historial", "reanudar_en",
                  "error", "error_nodo", "reintentos", "creado_en", "actualizado_en"]


class FlowSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = FlowSettings
        fields = ["max_reintentos", "backoff_segundos"]
        extra_kwargs = {"max_reintentos": {"max_value": 10}, "backoff_segundos": {"max_value": 3600}}


class SimularSerializer(serializers.Serializer):
    mensajes = serializers.ListField(child=serializers.CharField(allow_blank=True), required=False,
                                     default=list)
    contexto = serializers.DictField(required=False, default=dict)
    # Si no se envía, se simula la última versión (o la indicada por número).
    numero = serializers.IntegerField(required=False)
    grafo = serializers.DictField(required=False)
    # Precarga las variables `contacto.*` con los datos del contacto (solo lectura).
    contacto_id = serializers.IntegerField(required=False)

    def validate_grafo(self, value):
        errores = validar_grafo(value)
        if errores:
            raise serializers.ValidationError(errores)
        return value


class RestaurarSerializer(serializers.Serializer):
    numero = serializers.IntegerField()


class ProcesarEventoSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=["mensaje", "comentario"], default="mensaje")
    texto = serializers.CharField(allow_blank=True, default="")
    contacto_id = serializers.IntegerField(required=False)
    conversacion_id = serializers.IntegerField(required=False)
