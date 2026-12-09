from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django_otp.plugins.otp_totp.models import TOTPDevice
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.models import (
    Department,
    Organization,
    PermissionCode,
    Role,
    SecurityAuditLog,
    User,
)
from apps.core.permissions import is_platform_only_permission
from apps.core.validators import validate_safe_image


class HealthWorkerSerializer(serializers.Serializer):
    estado = serializers.CharField()
    ultimo_latido = serializers.DateTimeField(allow_null=True, required=False)
    trabajos_atascados = serializers.IntegerField(required=False)


class HealthIASerializer(serializers.Serializer):
    estado = serializers.CharField()
    activos = serializers.IntegerField(required=False)
    modo_mock = serializers.IntegerField(required=False)


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()
    app_env = serializers.CharField()
    outbound_mode = serializers.CharField()
    database = serializers.CharField()
    worker = HealthWorkerSerializer()
    ia = HealthIASerializer()


class PublicBrandingSerializer(serializers.ModelSerializer):
    logo_claro_url = serializers.SerializerMethodField()
    logo_oscuro_url = serializers.SerializerMethodField()
    favicon_url = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = [
            "id",
            "nombre",
            "nombre_corto",
            "eslogan",
            "logo_claro_url",
            "logo_oscuro_url",
            "favicon_url",
            "color_primario",
            "color_secundario",
            "politica_privacidad_url",
        ]

    @extend_schema_field(serializers.URLField(allow_null=True))
    def get_logo_claro_url(self, obj: Organization) -> str | None:
        return self._abs_url(obj.logo_claro)

    @extend_schema_field(serializers.URLField(allow_null=True))
    def get_logo_oscuro_url(self, obj: Organization) -> str | None:
        return self._abs_url(obj.logo_oscuro)

    @extend_schema_field(serializers.URLField(allow_null=True))
    def get_favicon_url(self, obj: Organization) -> str | None:
        return self._abs_url(obj.favicon)

    def _abs_url(self, field) -> str | None:
        if not field:
            return None
        request = self.context.get("request")
        url = field.url
        return request.build_absolute_uri(url) if request else url


class OrganizationSerializer(PublicBrandingSerializer):
    outbound_mode = serializers.SerializerMethodField()
    limpiar_logo_claro = serializers.BooleanField(write_only=True, required=False, default=False)
    limpiar_logo_oscuro = serializers.BooleanField(write_only=True, required=False, default=False)
    limpiar_favicon = serializers.BooleanField(write_only=True, required=False, default=False)

    class Meta(PublicBrandingSerializer.Meta):
        fields = PublicBrandingSerializer.Meta.fields + [
            "descripcion",
            "logo_claro",
            "logo_oscuro",
            "favicon",
            "limpiar_logo_claro",
            "limpiar_logo_oscuro",
            "limpiar_favicon",
            "zona_horaria",
            "idioma",
            "sitio_web",
            "correo_contacto",
            "telefono_contacto",
            "direccion",
            "outbound_mode",
            "actualizado_en",
        ]
        extra_kwargs = {
            "logo_claro": {"write_only": True, "required": False, "allow_null": True},
            "logo_oscuro": {"write_only": True, "required": False, "allow_null": True},
            "favicon": {"write_only": True, "required": False, "allow_null": True},
        }

    @extend_schema_field(serializers.CharField())
    def get_outbound_mode(self, _obj: Organization) -> str:
        return settings.OUTBOUND_MODE

    def validate_logo_claro(self, value):
        return validate_safe_image(value)

    def validate_logo_oscuro(self, value):
        return validate_safe_image(value)

    def validate_favicon(self, value):
        return validate_safe_image(value)

    def update(self, instance: Organization, validated_data: dict):
        if validated_data.pop("limpiar_logo_claro", False):
            instance.logo_claro = None
        if validated_data.pop("limpiar_logo_oscuro", False):
            instance.logo_oscuro = None
        if validated_data.pop("limpiar_favicon", False):
            instance.favicon = None
        return super().update(instance, validated_data)


class PermissionCodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = PermissionCode
        fields = ["id", "codigo", "modulo", "entidad", "accion", "descripcion"]


class RoleSerializer(serializers.ModelSerializer):
    permisos_codigos = serializers.SlugRelatedField(
        source="permisos",
        slug_field="codigo",
        many=True,
        queryset=PermissionCode.objects.all(),
        required=False,
    )
    usuarios_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Role
        fields = [
            "id",
            "nombre",
            "descripcion",
            "es_sistema",
            "permisos_codigos",
            "usuarios_count",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["es_sistema", "creado_en", "actualizado_en"]

    def validate_permisos_codigos(self, value: list[PermissionCode]):
        request = self.context.get("request")
        is_platform = bool(request and request.user and request.user.es_admin_plataforma)
        if not is_platform:
            prohibidos = [p.codigo for p in value if is_platform_only_permission(p.codigo)]
            if prohibidos:
                raise serializers.ValidationError(
                    f"Los siguientes permisos están reservados a la plataforma: {', '.join(prohibidos)}."
                )
        return value


class DepartmentSerializer(serializers.ModelSerializer):
    usuarios_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Department
        fields = [
            "id",
            "nombre",
            "descripcion",
            "color",
            "activo",
            "usuarios_count",
            "creado_en",
            "actualizado_en",
        ]
        read_only_fields = ["creado_en", "actualizado_en"]


class UserSerializer(serializers.ModelSerializer):
    rol_nombre = serializers.CharField(source="rol.nombre", read_only=True, default=None)
    departamentos_detalle = DepartmentSerializer(
        source="departamentos", many=True, read_only=True
    )
    departamentos_ids = serializers.PrimaryKeyRelatedField(
        source="departamentos",
        many=True,
        queryset=Department.objects.all(),
        required=False,
        write_only=True,
    )
    password = serializers.CharField(write_only=True, required=False, min_length=8)
    tiene_2fa_activo = serializers.SerializerMethodField()
    google_vinculado = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "nombre_completo",
            "rol",
            "rol_nombre",
            "departamentos_detalle",
            "departamentos_ids",
            "telefono",
            "firma_chat",
            "en_servicio",
            "requiere_2fa",
            "tiene_2fa_activo",
            "google_vinculado",
            "google_email",
            "google_vinculado_en",
            "avatar",
            "avatar_url",
            "is_active",
            "is_superuser",
            "password",
            "last_login",
            "creado_en",
        ]
        read_only_fields = [
            "is_superuser",
            "last_login",
            "creado_en",
            "google_vinculado",
            "google_email",
            "google_vinculado_en",
        ]
        extra_kwargs = {
            "avatar": {"write_only": True, "required": False, "allow_null": True},
        }

    @extend_schema_field(serializers.BooleanField())
    def get_tiene_2fa_activo(self, obj: User) -> bool:
        return TOTPDevice.objects.filter(user=obj, confirmed=True).exists()

    @extend_schema_field(serializers.BooleanField())
    def get_google_vinculado(self, obj: User) -> bool:
        return bool(obj.google_sub)

    @extend_schema_field(serializers.URLField(allow_null=True))
    def get_avatar_url(self, obj: User) -> str | None:
        if not obj.avatar:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(obj.avatar.url) if request else obj.avatar.url

    def validate_avatar(self, value):
        return validate_safe_image(value)

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate_rol(self, value: Role | None):
        request = self.context.get("request")
        if value and request and request.user.organizacion_id:
            if value.organizacion_id != request.user.organizacion_id:
                raise serializers.ValidationError("El rol seleccionado no pertenece a tu organización.")
        return value

    def validate_departamentos_ids(self, value: list[Department]):
        request = self.context.get("request")
        if request and request.user.organizacion_id:
            for dep in value:
                if dep.organizacion_id != request.user.organizacion_id:
                    raise serializers.ValidationError(
                        "Uno de los departamentos no pertenece a tu organización."
                    )
        return value

    def create(self, validated_data: dict):
        password = validated_data.pop("password", None)
        if not password:
            raise serializers.ValidationError({"password": ["La contraseña es requerida al crear un usuario."]})
        departamentos = validated_data.pop("departamentos", [])
        email = validated_data["email"].lower().strip()
        validated_data["email"] = email
        validated_data["username"] = email
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        if departamentos:
            user.departamentos.set(departamentos)
        return user

    def update(self, instance: User, validated_data: dict):
        password = validated_data.pop("password", None)
        departamentos = validated_data.pop("departamentos", None)
        if "email" in validated_data:
            email = validated_data["email"].lower().strip()
            validated_data["email"] = email
            validated_data["username"] = email
        for attr, val in validated_data.items():
            setattr(instance, attr, val)
        if password:
            instance.set_password(password)
        instance.save()
        if departamentos is not None:
            instance.departamentos.set(departamentos)
        return instance


class MeSerializer(UserSerializer):
    permisos = serializers.SerializerMethodField()
    organizacion_detalle = PublicBrandingSerializer(source="organizacion", read_only=True)

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["permisos", "organizacion_detalle", "debe_cambiar_password"]
        read_only_fields = UserSerializer.Meta.read_only_fields + ["debe_cambiar_password"]

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_permisos(self, obj: User) -> list[str]:
        return obj.get_permisos_codigos()


class LoginRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    totp_code = serializers.CharField(required=False, allow_blank=True, max_length=10)


class LoginResponseSerializer(serializers.Serializer):
    access = serializers.CharField(required=False)
    refresh = serializers.CharField(required=False)
    requires_2fa = serializers.BooleanField(default=False)
    user = MeSerializer(required=False)


class AuthProvidersSerializer(serializers.Serializer):
    google_enabled = serializers.BooleanField()


class GoogleAuthStartRequestSerializer(serializers.Serializer):
    redirect_uri = serializers.URLField(required=False, allow_blank=True)


class GoogleAuthStartResponseSerializer(serializers.Serializer):
    authorization_url = serializers.URLField()


class GoogleAuthCallbackRequestSerializer(serializers.Serializer):
    code = serializers.CharField()
    state = serializers.CharField()


class GoogleLoginResponseSerializer(LoginResponseSerializer):
    challenge_token = serializers.CharField(required=False)


class GoogleVerify2FARequestSerializer(serializers.Serializer):
    challenge_token = serializers.CharField()
    totp_code = serializers.CharField(min_length=6, max_length=10)


class RefreshRequestSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class LogoutRequestSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=False, allow_blank=True)


class ChangePasswordSerializer(serializers.Serializer):
    password_actual = serializers.CharField(write_only=True)
    password_nuevo = serializers.CharField(write_only=True, min_length=8)

    def validate_password_nuevo(self, value):
        validate_password(value)
        return value


class TwoFASetupResponseSerializer(serializers.Serializer):
    secret = serializers.CharField()
    otpauth_url = serializers.CharField()
    qr_data_url = serializers.CharField()


class TwoFACodeSerializer(serializers.Serializer):
    code = serializers.CharField(min_length=6, max_length=8)


class SecurityAuditLogSerializer(serializers.ModelSerializer):
    usuario_nombre = serializers.CharField(
        source="usuario.nombre_completo", read_only=True, default=""
    )

    class Meta:
        model = SecurityAuditLog
        fields = [
            "id",
            "evento",
            "usuario",
            "usuario_nombre",
            "email_referencia",
            "ip",
            "user_agent",
            "exito",
            "detalle",
            "creado_en",
        ]
