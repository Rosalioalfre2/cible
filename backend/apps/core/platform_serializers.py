from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from apps.core.models import Organization, OrganizationDomain, User


class DominioSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationDomain
        fields = ["id", "dominio", "es_principal", "creado_en"]
        read_only_fields = ["id", "creado_en"]

    def validate_dominio(self, value: str) -> str:
        value = OrganizationDomain.normalizar_dominio(value)
        qs = OrganizationDomain.objects.filter(dominio__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ese dominio ya está asignado a una organización.")
        return value


class OrganizacionSerializer(serializers.ModelSerializer):
    dominios = DominioSerializer(many=True, read_only=True)

    class Meta:
        model = Organization
        fields = [
            "id", "nombre", "slug", "nombre_corto", "eslogan", "descripcion", "estado",
            "zona_horaria", "idioma", "sitio_web", "correo_contacto", "telefono_contacto",
            "direccion", "creado_en", "dominios",
        ]
        read_only_fields = ["id", "estado", "creado_en", "dominios"]

    def validate_slug(self, value: str) -> str:
        value = value.strip().lower()
        qs = Organization.objects.filter(slug__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe una organización con ese slug.")
        return value


class OrganizacionAltaSerializer(serializers.ModelSerializer):
    """Entrada del alta: datos de la organización más su primer administrador."""

    dominio = serializers.CharField(required=False, allow_blank=True, max_length=255)
    admin_email = serializers.EmailField()
    admin_nombre = serializers.CharField(max_length=160)
    admin_password = serializers.CharField(
        required=False, allow_blank=True, write_only=True, help_text="Si se omite, se genera una temporal."
    )

    class Meta:
        model = Organization
        fields = [
            "nombre", "slug", "nombre_corto", "eslogan", "zona_horaria", "idioma",
            "dominio", "admin_email", "admin_nombre", "admin_password",
        ]
        extra_kwargs = {"nombre": {"required": True}, "slug": {"required": False}}

    def validate_slug(self, value):
        return OrganizacionSerializer().validate_slug(value)

    def validate_dominio(self, value):
        return DominioSerializer().validate_dominio(value) if value else ""

    def validate_admin_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "Ya existe un usuario con ese correo (el correo es único en toda la plataforma)."
            )
        return value.lower().strip()

    def validate_admin_password(self, value):
        if value:
            validate_password(value)
        return value


class AdminCreadoSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    email = serializers.EmailField()
    nombre_completo = serializers.CharField()
    password_temporal = serializers.CharField(help_text="Se muestra una sola vez.")


class OrganizacionAltaRespuestaSerializer(serializers.Serializer):
    organizacion = OrganizacionSerializer()
    administrador = AdminCreadoSerializer()


class EntrarComoRequestSerializer(serializers.Serializer):
    usuario_id = serializers.IntegerField(required=False, help_text="Usuario destino; por defecto el primer administrador.")


class EntrarComoRespuestaSerializer(serializers.Serializer):
    access = serializers.CharField()
    expira_en = serializers.DateTimeField()
    usuario_email = serializers.EmailField()
    organizacion_id = serializers.IntegerField()


class _ConteoSerializer(serializers.Serializer):
    total = serializers.IntegerField()


class UsuariosMetricaSerializer(_ConteoSerializer):
    activos = serializers.IntegerField()


class CanalesMetricaSerializer(_ConteoSerializer):
    activos = serializers.IntegerField()


class MetricasOrganizacionSerializer(serializers.Serializer):
    organizacion_id = serializers.IntegerField()
    usuarios = UsuariosMetricaSerializer()
    canales = CanalesMetricaSerializer()
    conversaciones_mes = serializers.IntegerField()
    consumo_ia = serializers.ListField(child=serializers.DictField())
