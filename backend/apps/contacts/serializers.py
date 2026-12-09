from datetime import timedelta

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.contacts.models import (
    AlliedOrganization,
    Contact,
    ContactTag,
    CustomFieldDefinition,
    HabeasDataRecord,
    HabeasDataRequest,
)
from apps.contacts.validators import normalize_phone, validate_custom_fields
from apps.core.audit import obtener_ip_cliente
from apps.core.models import User


class ContactTagSerializer(serializers.ModelSerializer):
    contactos_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = ContactTag
        fields = [
            "id",
            "nombre",
            "color",
            "descripcion",
            "contactos_count",
            "creado_en",
        ]
        read_only_fields = ["creado_en"]


class CustomFieldDefinitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomFieldDefinition
        fields = [
            "id",
            "entidad",
            "clave",
            "etiqueta",
            "tipo",
            "opciones",
            "requerido",
            "orden",
            "activo",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["creado_en", "actualizado_en"]

    def validate(self, attrs):
        tipo = attrs.get("tipo", getattr(self.instance, "tipo", None))
        opciones = attrs.get("opciones", getattr(self.instance, "opciones", []))
        if tipo == CustomFieldDefinition.TipoDato.SELECCION:
            if not isinstance(opciones, list) or len(opciones) == 0:
                raise serializers.ValidationError(
                    {"opciones": ["Debes definir al menos una opción para campos tipo lista."]}
                )
        return attrs


class AlliedOrganizationSerializer(serializers.ModelSerializer):
    contactos_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = AlliedOrganization
        fields = [
            "id",
            "nombre",
            "siglas",
            "tipo",
            "sector",
            "sitio_web",
            "correo",
            "telefono",
            "direccion",
            "ciudad",
            "pais",
            "campos_dinamicos",
            "notas",
            "activo",
            "contactos_count",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["creado_en", "actualizado_en"]

    def validate_telefono(self, value: str) -> str:
        return normalize_phone(value)

    def validate_campos_dinamicos(self, value):
        request = self.context.get("request")
        org_id = request.user.organizacion_id if request and request.user.is_authenticated else None
        if not org_id:
            return value or {}
        return validate_custom_fields(
            org_id,
            CustomFieldDefinition.Entidad.ORGANIZACION_ALIADA,
            value,
            existing=self.instance.campos_dinamicos if self.instance else None,
            partial=self.partial,
        )


class HabeasDataRecordSerializer(serializers.ModelSerializer):
    registrado_por_nombre = serializers.CharField(
        source="registrado_por.nombre_completo", read_only=True, default=None
    )

    class Meta:
        model = HabeasDataRecord
        fields = [
            "id",
            "contacto",
            "estado",
            "canal",
            "fuente",
            "evidencia",
            "registrado_por",
            "registrado_por_nombre",
            "ip",
            "creado_en",
        ]
        read_only_fields = ["contacto", "registrado_por", "ip", "creado_en"]


class HabeasDataUpdateSerializer(serializers.Serializer):
    estado = serializers.ChoiceField(choices=Contact.HabeasDataEstado.choices)
    canal = serializers.CharField(max_length=40, required=False, default="manual")
    fuente = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    evidencia = serializers.CharField(required=False, allow_blank=True, default="")


class HabeasDataRequestSerializer(serializers.ModelSerializer):
    contacto_nombre = serializers.CharField(
        source="contacto.nombre_completo", read_only=True, default=None
    )
    contacto_correo = serializers.CharField(source="contacto.correo", read_only=True, default=None)
    contacto_telefono = serializers.CharField(
        source="contacto.telefono", read_only=True, default=None
    )
    solicitado_por_nombre = serializers.CharField(
        source="solicitado_por.nombre_completo", read_only=True, default=None
    )
    aprobado_por_nombre = serializers.CharField(
        source="aprobado_por.nombre_completo", read_only=True, default=None
    )
    ejecutado_por_nombre = serializers.CharField(
        source="ejecutado_por.nombre_completo", read_only=True, default=None
    )
    plazo_dias = serializers.IntegerField(
        min_value=1, max_value=90, required=False, write_only=True
    )
    fecha_limite = serializers.DateField(
        required=False,
        input_formats=["iso-8601", "%Y-%m-%d", "%d/%m/%Y"],
    )
    dias_restantes = serializers.SerializerMethodField()
    vencida = serializers.SerializerMethodField()
    semaforo_plazo = serializers.SerializerMethodField()

    class Meta:
        model = HabeasDataRequest
        fields = [
            "id",
            "codigo",
            "contacto",
            "contacto_id_snapshot",
            "contacto_resumen",
            "contacto_nombre",
            "contacto_correo",
            "contacto_telefono",
            "tipo",
            "estado",
            "canal_solicitud",
            "solicitante_nombre",
            "solicitante_identificacion",
            "motivo",
            "formato_exportacion",
            "fecha_limite",
            "plazo_dias",
            "dias_restantes",
            "vencida",
            "semaforo_plazo",
            "solicitado_por",
            "solicitado_por_nombre",
            "aprobado_por",
            "aprobado_por_nombre",
            "ejecutado_por",
            "ejecutado_por_nombre",
            "decision_nota",
            "resultado_resumen",
            "aprobada_en",
            "completada_en",
            "rechazada_en",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = [
            "codigo",
            "contacto_id_snapshot",
            "contacto_resumen",
            "estado",
            "solicitado_por",
            "aprobado_por",
            "ejecutado_por",
            "decision_nota",
            "resultado_resumen",
            "aprobada_en",
            "completada_en",
            "rechazada_en",
            "creado_en",
            "actualizado_en",
        ]

    @extend_schema_field(serializers.IntegerField())
    def get_dias_restantes(self, obj: HabeasDataRequest) -> int:
        return (obj.fecha_limite - timezone.localdate()).days

    @extend_schema_field(serializers.BooleanField())
    def get_vencida(self, obj: HabeasDataRequest) -> bool:
        if obj.estado not in (
            HabeasDataRequest.Estado.PENDIENTE,
            HabeasDataRequest.Estado.APROBADA,
        ):
            return False
        return obj.fecha_limite < timezone.localdate()

    @extend_schema_field(serializers.CharField())
    def get_semaforo_plazo(self, obj: HabeasDataRequest) -> str:
        if obj.estado not in (
            HabeasDataRequest.Estado.PENDIENTE,
            HabeasDataRequest.Estado.APROBADA,
        ):
            return "cerrada"
        days = (obj.fecha_limite - timezone.localdate()).days
        if days < 0:
            return "vencida"
        if days <= 3:
            return "por_vencer"
        return "en_tiempo"

    def validate_contacto(self, value: Contact | None):
        if value is None:
            raise serializers.ValidationError("Debes seleccionar un contacto válido.")
        request = self.context.get("request")
        if request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "El contacto seleccionado no pertenece a tu organización."
                )
        return value

    def validate(self, attrs):
        if not self.instance and not attrs.get("contacto"):
            raise serializers.ValidationError({"contacto": ["Debes seleccionar un contacto."]})
        plazo_dias = attrs.pop("plazo_dias", None)
        if not attrs.get("fecha_limite"):
            days = plazo_dias if plazo_dias is not None else 15
            attrs["fecha_limite"] = timezone.localdate() + timedelta(days=days)
        elif not self.instance and attrs["fecha_limite"] < timezone.localdate():
            raise serializers.ValidationError(
                {"fecha_limite": ["La fecha límite no puede ser anterior al día de hoy."]}
            )
        return attrs


class HabeasDataRequestDecisionSerializer(serializers.Serializer):
    decision_nota = serializers.CharField(required=False, allow_blank=True, default="")
    ejecutar_ahora = serializers.BooleanField(required=False, default=False)


class HabeasDataRequestRejectSerializer(serializers.Serializer):
    decision_nota = serializers.CharField(min_length=3, max_length=1000)


class HabeasDataRequestExecuteSerializer(serializers.Serializer):
    formato = serializers.ChoiceField(
        choices=HabeasDataRequest.FormatoExportacion.choices,
        required=False,
    )


class HabeasDataRequestSummarySerializer(serializers.Serializer):
    pendientes = serializers.IntegerField()
    aprobadas = serializers.IntegerField()
    completadas = serializers.IntegerField()
    rechazadas = serializers.IntegerField()
    canceladas = serializers.IntegerField()
    vencidas = serializers.IntegerField()
    por_vencer = serializers.IntegerField()


class ContactSerializer(serializers.ModelSerializer):
    etiquetas_detalle = ContactTagSerializer(source="etiquetas", many=True, read_only=True)
    etiquetas_ids = serializers.PrimaryKeyRelatedField(
        source="etiquetas",
        many=True,
        queryset=ContactTag.objects.all(),
        required=False,
        write_only=True,
    )
    organizacion_aliada_nombre = serializers.CharField(
        source="organizacion_aliada.nombre", read_only=True, default=None
    )
    propietario_nombre = serializers.CharField(
        source="propietario.nombre_completo", read_only=True, default=None
    )

    class Meta:
        model = Contact
        fields = [
            "id",
            "organizacion_aliada",
            "organizacion_aliada_nombre",
            "nombre",
            "apellido",
            "nombre_completo",
            "correo",
            "telefono",
            "whatsapp_id",
            "instagram_handle",
            "facebook_psid",
            "cargo",
            "ciudad",
            "pais",
            "canal_origen",
            "propietario",
            "propietario_nombre",
            "etiquetas_detalle",
            "etiquetas_ids",
            "campos_dinamicos",
            "notas",
            "habeas_data_estado",
            "habeas_data_fecha",
            "habeas_data_canal",
            "habeas_data_nota",
            "activo",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = [
            "nombre_completo",
            "habeas_data_fecha",
            "creado_en",
            "actualizado_en",
        ]

    def validate_telefono(self, value: str) -> str:
        return normalize_phone(value)

    def validate_organizacion_aliada(self, value: AlliedOrganization | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "La organización aliada seleccionada no pertenece a tu organización."
                )
        return value

    def validate_propietario(self, value: User | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError(
                    "El responsable seleccionado no pertenece a tu organización."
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

    def validate_campos_dinamicos(self, value):
        request = self.context.get("request")
        org_id = request.user.organizacion_id if request and request.user.is_authenticated else None
        if not org_id:
            return value or {}
        return validate_custom_fields(
            org_id,
            CustomFieldDefinition.Entidad.CONTACTO,
            value,
            existing=self.instance.campos_dinamicos if self.instance else None,
            partial=self.partial,
        )

    def validate(self, attrs):
        # Si aún no hay campos_dinamicos en create, validar campos obligatorios definidos en BD
        request = self.context.get("request")
        org_id = request.user.organizacion_id if request and request.user.is_authenticated else None
        if org_id and not self.instance and "campos_dinamicos" not in attrs:
            attrs["campos_dinamicos"] = validate_custom_fields(
                org_id,
                CustomFieldDefinition.Entidad.CONTACTO,
                {},
                partial=False,
            )
        return attrs

    def create(self, validated_data: dict):
        etiquetas = validated_data.pop("etiquetas", [])
        request = self.context.get("request")
        hd_estado = validated_data.get("habeas_data_estado", Contact.HabeasDataEstado.PENDIENTE)
        if hd_estado != Contact.HabeasDataEstado.PENDIENTE:
            validated_data["habeas_data_fecha"] = timezone.now()
            validated_data.setdefault("habeas_data_canal", validated_data.get("canal_origen", "manual"))
        contact = Contact.objects.create(**validated_data)
        if etiquetas:
            contact.etiquetas.set(etiquetas)
        if hd_estado != Contact.HabeasDataEstado.PENDIENTE:
            HabeasDataRecord.objects.create(
                organizacion=contact.organizacion,
                contacto=contact,
                estado=hd_estado,
                canal=contact.habeas_data_canal or "manual",
                fuente="alta_contacto",
                evidencia=contact.habeas_data_nota,
                registrado_por=request.user if request and request.user.is_authenticated else None,
                ip=obtener_ip_cliente(request),
            )
        return contact

    def update(self, instance: Contact, validated_data: dict):
        etiquetas = validated_data.pop("etiquetas", None)
        request = self.context.get("request")
        prev_hd = instance.habeas_data_estado
        new_hd = validated_data.get("habeas_data_estado", prev_hd)
        if new_hd != prev_hd:
            validated_data["habeas_data_fecha"] = timezone.now()

        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        instance.save()
        if etiquetas is not None:
            instance.etiquetas.set(etiquetas)

        if new_hd != prev_hd:
            HabeasDataRecord.objects.create(
                organizacion=instance.organizacion,
                contacto=instance,
                estado=new_hd,
                canal=instance.habeas_data_canal or "manual",
                fuente="actualizacion_contacto",
                evidencia=instance.habeas_data_nota,
                registrado_por=request.user if request and request.user.is_authenticated else None,
                ip=obtener_ip_cliente(request),
            )
        return instance


class ContactImportSerializer(serializers.Serializer):
    archivo = serializers.FileField()
    actualizar_existentes = serializers.BooleanField(required=False, default=True)


class ContactImportResultSerializer(serializers.Serializer):
    creados = serializers.IntegerField()
    actualizados = serializers.IntegerField()
    omitidos = serializers.IntegerField()
    errores = serializers.ListField(child=serializers.DictField())


class Contact360Serializer(serializers.Serializer):
    contacto = ContactSerializer()
    definiciones_campos = CustomFieldDefinitionSerializer(many=True)
    historial_habeas_data = HabeasDataRecordSerializer(many=True)
    solicitudes_habeas_data = HabeasDataRequestSerializer(many=True)
    casos = serializers.ListField(child=serializers.DictField())
    actividades_proximas = serializers.ListField(child=serializers.DictField())
    historial_cambios = serializers.ListField(child=serializers.DictField())
    metricas = serializers.DictField()
    resumenes_ia = serializers.ListField(child=serializers.DictField())

    @extend_schema_field(serializers.DictField())
    def to_representation(self, instance):
        return instance


class DuplicateGroupSerializer(serializers.Serializer):
    coincide_por = serializers.ListField(child=serializers.CharField())
    contactos = ContactSerializer(many=True)


class ContactMergeSerializer(serializers.Serializer):
    principal = serializers.IntegerField()
    duplicados = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)


class ContactTimelineEventSerializer(serializers.Serializer):
    conversacion_id = serializers.IntegerField()
    canal = serializers.CharField()
    canal_tipo = serializers.CharField()
    asunto = serializers.CharField(allow_blank=True)
    tipo = serializers.CharField()
    direccion = serializers.CharField()
    contenido = serializers.CharField(allow_blank=True)
    autor = serializers.CharField(allow_null=True)
    es_bot = serializers.BooleanField()
    fecha = serializers.CharField(allow_null=True)
