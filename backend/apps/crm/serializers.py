from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.contacts.models import AlliedOrganization, Contact, ContactTag
from apps.contacts.serializers import ContactTagSerializer
from apps.core.models import Department, User
from apps.crm.models import (
    ActivityType,
    Board,
    BoardStage,
    Case,
    CaseActivity,
    CaseDerivation,
    CaseNote,
)
from apps.crm.services import compute_case_semaphore


class BoardStageSerializer(serializers.ModelSerializer):
    casos_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = BoardStage
        fields = [
            "id",
            "tablero",
            "nombre",
            "descripcion",
            "color",
            "orden",
            "es_inicial",
            "es_cierre_exitoso",
            "es_cierre_descartado",
            "sla_horas",
            "activo",
            "casos_count",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["creado_en", "actualizado_en"]

    def validate_tablero(self, value: Board):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El tablero no pertenece a tu organización.")
        return value


class BoardStageNestedSerializer(serializers.ModelSerializer):
    """Para crear etapas iniciales junto con un tablero nuevo."""

    class Meta:
        model = BoardStage
        fields = [
            "nombre",
            "descripcion",
            "color",
            "orden",
            "es_inicial",
            "es_cierre_exitoso",
            "es_cierre_descartado",
            "sla_horas",
            "activo",
        ]


class BoardSerializer(serializers.ModelSerializer):
    etapas = BoardStageSerializer(many=True, read_only=True)
    etapas_iniciales = BoardStageNestedSerializer(many=True, write_only=True, required=False)
    departamento_responsable_nombre = serializers.CharField(
        source="departamento_responsable.nombre", read_only=True, default=None
    )
    casos_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Board
        fields = [
            "id",
            "nombre",
            "descripcion",
            "icono",
            "color",
            "es_predeterminado",
            "departamento_responsable",
            "departamento_responsable_nombre",
            "activo",
            "etapas",
            "etapas_iniciales",
            "casos_count",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["creado_en", "actualizado_en"]

    def validate_departamento_responsable(self, value: Department | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "El departamento no pertenece a tu organización."
                )
        return value

    def create(self, validated_data: dict):
        etapas_iniciales = validated_data.pop("etapas_iniciales", [])
        board = Board.objects.create(**validated_data)
        for idx, stage_data in enumerate(etapas_iniciales):
            stage_data.setdefault("orden", idx)
            BoardStage.objects.create(tablero=board, **stage_data)
        return board


class StageReorderSerializer(serializers.Serializer):
    etapas_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        min_length=1,
    )


class ActivityTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivityType
        fields = [
            "id",
            "nombre",
            "icono",
            "color",
            "dias_defecto",
            "orden",
            "activo",
            "creado_en",
        ]
        read_only_fields = ["creado_en"]


class CaseActivitySerializer(serializers.ModelSerializer):
    tipo_nombre = serializers.CharField(source="tipo.nombre", read_only=True)
    tipo_color = serializers.CharField(source="tipo.color", read_only=True)
    tipo_icono = serializers.CharField(source="tipo.icono", read_only=True)
    caso_codigo = serializers.CharField(source="caso.codigo", read_only=True)
    caso_titulo = serializers.CharField(source="caso.titulo", read_only=True)
    asignado_a_nombre = serializers.CharField(
        source="asignado_a.nombre_completo", read_only=True, default=None
    )
    semaforo = serializers.CharField(read_only=True)

    class Meta:
        model = CaseActivity
        fields = [
            "id",
            "caso",
            "caso_codigo",
            "caso_titulo",
            "tipo",
            "tipo_nombre",
            "tipo_color",
            "tipo_icono",
            "resumen",
            "nota",
            "fecha_vencimiento",
            "hora_vencimiento",
            "asignado_a",
            "asignado_a_nombre",
            "creado_por",
            "estado",
            "semaforo",
            "completada_en",
            "completada_por",
            "resultado",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = [
            "creado_por",
            "estado",
            "completada_en",
            "completada_por",
            "resultado",
            "creado_en",
            "actualizado_en",
        ]

    def validate_caso(self, value: Case):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El caso no pertenece a tu organización.")
        return value

    def validate_tipo(self, value: ActivityType):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "El tipo de actividad no pertenece a tu organización."
                )
        return value

    def validate_asignado_a(self, value: User | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "El usuario asignado no pertenece a tu organización."
                )
        return value


class CompleteActivitySerializer(serializers.Serializer):
    resultado = serializers.CharField(required=False, allow_blank=True, default="")


class CaseNoteSerializer(serializers.ModelSerializer):
    autor_nombre = serializers.CharField(
        source="autor.nombre_completo", read_only=True, default="Sistema"
    )
    menciones_ids = serializers.PrimaryKeyRelatedField(
        source="menciones",
        many=True,
        queryset=User.objects.all(),
        required=False,
        write_only=True,
    )
    menciones_detalle = serializers.SerializerMethodField()

    class Meta:
        model = CaseNote
        fields = [
            "id",
            "caso",
            "autor",
            "autor_nombre",
            "tipo",
            "cuerpo",
            "es_interna",
            "menciones_ids",
            "menciones_detalle",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["autor", "creado_en", "actualizado_en"]

    @extend_schema_field(serializers.ListField(child=serializers.DictField()))
    def get_menciones_detalle(self, obj: CaseNote) -> list[dict]:
        return [
            {"id": u.id, "nombre": u.nombre_completo or u.email}
            for u in obj.menciones.all()
        ]

    def validate_caso(self, value: Case):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El caso no pertenece a tu organización.")
        return value

    def validate_menciones_ids(self, value: list[User]):
        request = self.context.get("request")
        if request and request.user.organizacion_id:
            for u in value:
                if u.organizacion_id != request.user.organizacion_id:
                    raise serializers.ValidationError(
                        "Uno de los usuarios mencionados no pertenece a tu organización."
                    )
        return value


class CaseDerivationSerializer(serializers.ModelSerializer):
    departamento_origen_nombre = serializers.CharField(
        source="departamento_origen.nombre", read_only=True, default=None
    )
    departamento_destino_nombre = serializers.CharField(
        source="departamento_destino.nombre", read_only=True
    )
    usuario_destino_nombre = serializers.CharField(
        source="usuario_destino.nombre_completo", read_only=True, default=None
    )
    derivado_por_nombre = serializers.CharField(
        source="derivado_por.nombre_completo", read_only=True, default=None
    )

    class Meta:
        model = CaseDerivation
        fields = [
            "id",
            "caso",
            "departamento_origen",
            "departamento_origen_nombre",
            "departamento_destino",
            "departamento_destino_nombre",
            "usuario_origen",
            "usuario_destino",
            "usuario_destino_nombre",
            "derivado_por",
            "derivado_por_nombre",
            "motivo",
            "creado_en",
        ]


class CaseSerializer(serializers.ModelSerializer):
    tablero_nombre = serializers.CharField(source="tablero.nombre", read_only=True)
    etapa_nombre = serializers.CharField(source="etapa.nombre", read_only=True)
    etapa_color = serializers.CharField(source="etapa.color", read_only=True)
    contacto_nombre = serializers.CharField(source="contacto.nombre_completo", read_only=True)
    contacto_telefono = serializers.CharField(source="contacto.telefono", read_only=True)
    contacto_correo = serializers.CharField(source="contacto.correo", read_only=True)
    organizacion_aliada_nombre = serializers.CharField(
        source="organizacion_aliada.nombre", read_only=True, default=None
    )
    departamento_nombre = serializers.CharField(
        source="departamento.nombre", read_only=True, default=None
    )
    asignado_a_nombre = serializers.CharField(
        source="asignado_a.nombre_completo", read_only=True, default=None
    )
    etiquetas_detalle = ContactTagSerializer(source="etiquetas", many=True, read_only=True)
    etiquetas_ids = serializers.PrimaryKeyRelatedField(
        source="etiquetas",
        many=True,
        queryset=ContactTag.objects.all(),
        required=False,
        write_only=True,
    )
    semaforo_actividad = serializers.SerializerMethodField()
    proxima_actividad = serializers.SerializerMethodField()

    class Meta:
        model = Case
        fields = [
            "id",
            "codigo",
            "titulo",
            "descripcion",
            "tablero",
            "tablero_nombre",
            "etapa",
            "etapa_nombre",
            "etapa_color",
            "contacto",
            "contacto_nombre",
            "contacto_telefono",
            "contacto_correo",
            "organizacion_aliada",
            "organizacion_aliada_nombre",
            "departamento",
            "departamento_nombre",
            "asignado_a",
            "asignado_a_nombre",
            "creado_por",
            "prioridad",
            "canal_origen",
            "conversacion_id",
            "fecha_limite",
            "posicion",
            "etiquetas_detalle",
            "etiquetas_ids",
            "datos_extra",
            "semaforo_actividad",
            "proxima_actividad",
            "cerrado_en",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["codigo", "creado_por", "cerrado_en", "creado_en", "actualizado_en"]

    def _get_semaforo_tuple(self, obj: Case):
        cache = getattr(obj, "_cached_semaforo_tuple", None)
        if cache is None:
            cache = compute_case_semaphore(obj)
            obj._cached_semaforo_tuple = cache
        return cache

    @extend_schema_field(serializers.CharField())
    def get_semaforo_actividad(self, obj: Case) -> str:
        return self._get_semaforo_tuple(obj)[0]

    @extend_schema_field(serializers.DictField(allow_null=True))
    def get_proxima_actividad(self, obj: Case) -> dict | None:
        return self._get_semaforo_tuple(obj)[1]

    def validate_tablero(self, value: Board):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El tablero no pertenece a tu organización.")
        return value

    def validate_contacto(self, value: Contact):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El contacto no pertenece a tu organización.")
        return value

    def validate_organizacion_aliada(self, value: AlliedOrganization | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "La organización aliada no pertenece a tu organización."
                )
        return value

    def validate_departamento(self, value: Department | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "El departamento no pertenece a tu organización."
                )
        return value

    def validate_asignado_a(self, value: User | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "El usuario asignado no pertenece a tu organización."
                )
        return value

    def validate_conversacion_id(self, value: int | None):
        request = self.context.get("request")
        if value is not None and request and request.user.organizacion_id:
            from apps.inbox.models import Conversation

            if not Conversation.objects.filter(
                pk=value, organizacion_id=request.user.organizacion_id
            ).exists():
                raise serializers.ValidationError(
                    "La conversación indicada no pertenece a tu organización."
                )
        return value

    def validate_etiquetas_ids(self, value: list[ContactTag]):
        request = self.context.get("request")
        if request and request.user.organizacion_id:
            for tag in value:
                if tag.organizacion_id != request.user.organizacion_id:
                    raise serializers.ValidationError(
                        "Una de las etiquetas no pertenece a tu organización."
                    )
        return value

    def validate(self, attrs):
        tablero = attrs.get("tablero", getattr(self.instance, "tablero", None))
        etapa = attrs.get("etapa", getattr(self.instance, "etapa", None))
        if tablero and etapa and etapa.tablero_id != tablero.id:
            raise serializers.ValidationError(
                {"etapa": ["La etapa seleccionada no pertenece al tablero indicado."]}
            )
        return attrs


class MoveStageSerializer(serializers.Serializer):
    etapa_id = serializers.IntegerField(min_value=1)
    tablero_id = serializers.IntegerField(min_value=1, required=False)
    posicion = serializers.IntegerField(min_value=0, required=False)
    nota = serializers.CharField(required=False, allow_blank=True, default="")


class DeriveCaseSerializer(serializers.Serializer):
    departamento_destino = serializers.IntegerField(min_value=1)
    usuario_destino = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    motivo = serializers.CharField(min_length=3)
    mantener_asignado = serializers.BooleanField(required=False, default=False)


class ChatterItemSerializer(serializers.Serializer):
    id = serializers.CharField()
    categoria = serializers.CharField()
    subtipo = serializers.CharField()
    fecha = serializers.DateTimeField()
    autor_id = serializers.IntegerField(allow_null=True)
    autor_nombre = serializers.CharField()
    titulo = serializers.CharField()
    descripcion = serializers.CharField(allow_blank=True)
    detalle = serializers.DictField()


class KanbanColumnSerializer(serializers.Serializer):
    etapa = BoardStageSerializer()
    total_casos = serializers.IntegerField()
    casos = CaseSerializer(many=True)


class KanbanBoardResponseSerializer(serializers.Serializer):
    tablero = BoardSerializer()
    columnas = KanbanColumnSerializer(many=True)


class CalendarEventSerializer(serializers.Serializer):
    id = serializers.CharField()
    tipo_evento = serializers.CharField()
    caso_id = serializers.IntegerField()
    caso_codigo = serializers.CharField()
    caso_titulo = serializers.CharField()
    titulo = serializers.CharField()
    fecha = serializers.DateField()
    hora = serializers.CharField(allow_null=True)
    estado = serializers.CharField()
    semaforo = serializers.CharField()
    color = serializers.CharField()
    tablero_id = serializers.IntegerField()
    etapa_nombre = serializers.CharField()
    asignado_a_nombre = serializers.CharField(allow_null=True)


class SemaphoreSummarySerializer(serializers.Serializer):
    vencidas = serializers.IntegerField()
    hoy = serializers.IntegerField()
    futuras = serializers.IntegerField()
    total_pendientes = serializers.IntegerField()


class IndicadorEtapaSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    nombre = serializers.CharField()
    color = serializers.CharField()
    orden = serializers.IntegerField()
    es_cierre_exitoso = serializers.BooleanField()
    es_cierre_descartado = serializers.BooleanField()
    cantidad = serializers.IntegerField()


class IndicadorTableroSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    nombre = serializers.CharField()
    color = serializers.CharField()
    total_casos = serializers.IntegerField()
    abiertos = serializers.IntegerField()
    cerrados_exitosos = serializers.IntegerField()
    cerrados_descartados = serializers.IntegerField()
    actividades_vencidas = serializers.IntegerField()
    actividades_hoy = serializers.IntegerField()
    actividades_futuras = serializers.IntegerField()
    casos_sin_actividad = serializers.IntegerField()
    etapas = IndicadorEtapaSerializer(many=True)
