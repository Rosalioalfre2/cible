import re

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils.text import slugify
from simple_history.models import HistoricalRecords

from apps.core.permissions import is_platform_only_permission
from apps.core.storage import org_avatar_upload_to, org_branding_upload_to
from apps.core.tenancy import OrgScopedManager

HEX_COLOR_VALIDATOR = RegexValidator(
    regex=r"^#[0-9A-Fa-f]{6}$",
    message="Ingresa un color hexadecimal válido (ejemplo: #0d9488).",
)

DOMAIN_VALIDATOR = RegexValidator(
    regex=r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$",
    flags=re.IGNORECASE,
    message=(
        "Ingresa un dominio o host válido sin esquema ni puerto "
        "(ejemplo: crm.ejemplo.org o localhost)."
    ),
)


class Organization(models.Model):
    """Identidad y configuración de marca blanca de la organización (100% editable desde UI)."""

    class Estado(models.TextChoices):
        ACTIVA = "activa", "Activa"
        SUSPENDIDA = "suspendida", "Suspendida"

    nombre = models.CharField(max_length=160, default="Mi Organización")
    slug = models.SlugField("Slug", max_length=80, unique=True, blank=True)
    nombre_corto = models.CharField(max_length=40, default="Cible")
    eslogan = models.CharField(
        max_length=220,
        blank=True,
        default="Plataforma de Comunicación y Gestión de Redes Sociales",
    )
    descripcion = models.TextField(blank=True, default="")
    logo_claro = models.ImageField(upload_to=org_branding_upload_to, blank=True, null=True)
    logo_oscuro = models.ImageField(upload_to=org_branding_upload_to, blank=True, null=True)
    favicon = models.ImageField(upload_to=org_branding_upload_to, blank=True, null=True)
    color_primario = models.CharField(
        max_length=7, default="#0d9488", validators=[HEX_COLOR_VALIDATOR]
    )
    color_secundario = models.CharField(
        max_length=7, default="#2563eb", validators=[HEX_COLOR_VALIDATOR]
    )
    zona_horaria = models.CharField(max_length=64, default="America/El_Salvador")
    idioma = models.CharField(max_length=10, default="es")
    sitio_web = models.URLField(blank=True, default="")
    correo_contacto = models.EmailField(blank=True, default="")
    telefono_contacto = models.CharField(max_length=40, blank=True, default="")
    direccion = models.CharField(max_length=255, blank=True, default="")
    politica_privacidad_url = models.URLField(blank=True, default="")
    estado = models.CharField(
        "Estado",
        max_length=20,
        choices=Estado.choices,
        default=Estado.ACTIVA,
        db_index=True,
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Organización"
        verbose_name_plural = "Organizaciones"
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(slug=""),
                name="org_slug_no_vacio",
            ),
            models.UniqueConstraint(
                Lower("slug"),
                name="uniq_org_slug_lower",
            ),
        ]

    @property
    def activo(self) -> bool:
        return self.estado == self.Estado.ACTIVA

    def _generar_slug_unico(self) -> str:
        base = slugify(self.nombre or self.nombre_corto or "organizacion") or "organizacion"
        base = base[:70].strip("-") or "organizacion"
        candidato = base
        sufijo_num = 2
        qs = Organization.objects.exclude(pk=self.pk)
        while qs.filter(slug__iexact=candidato).exists():
            sufijo = f"-{sufijo_num}"
            candidato = f"{base[: 80 - len(sufijo)]}{sufijo}"
            sufijo_num += 1
        return candidato

    def clean(self):
        super().clean()
        if self.slug:
            self.slug = self.slug.strip().lower()

    def save(self, *args, **kwargs):
        if self.slug:
            self.slug = self.slug.strip().lower()
        else:
            self.slug = self._generar_slug_unico()
            update_fields = kwargs.get("update_fields")
            if update_fields is not None and "slug" not in update_fields:
                kwargs["update_fields"] = list(update_fields) + ["slug"]
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.nombre


class OrganizationDomain(models.Model):
    """Dominio o subdominio asociado a una organización para resolución antes del login."""

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="dominios",
    )
    dominio = models.CharField(
        "Dominio",
        max_length=255,
        unique=True,
        db_index=True,
        validators=[DOMAIN_VALIDATOR],
    )
    es_principal = models.BooleanField("Es principal", default=False)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "Dominio de Organización"
        verbose_name_plural = "Dominios de Organización"
        ordering = ["-es_principal", "dominio"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(dominio=""),
                name="org_domain_dominio_no_vacio",
            ),
            models.UniqueConstraint(
                Lower("dominio"),
                name="uniq_org_domain_dominio_lower",
            ),
            models.UniqueConstraint(
                fields=["organizacion"],
                condition=models.Q(es_principal=True),
                name="uniq_org_domain_principal_por_org",
            ),
        ]

    @staticmethod
    def normalizar_dominio(valor: str) -> str:
        return (valor or "").strip().lower().rstrip(".")

    def clean(self):
        super().clean()
        self.dominio = self.normalizar_dominio(self.dominio)

    def save(self, *args, **kwargs):
        self.dominio = self.normalizar_dominio(self.dominio)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.dominio} ({self.organizacion.nombre_corto})"


class PermissionCode(models.Model):
    """Catálogo de permisos en BD (modulo:entidad:accion)."""

    codigo = models.CharField(max_length=100, unique=True, db_index=True)
    modulo = models.CharField(max_length=40, db_index=True)
    entidad = models.CharField(max_length=40)
    accion = models.CharField(max_length=40)
    descripcion = models.CharField(max_length=240, blank=True, default="")

    class Meta:
        verbose_name = "Permiso"
        verbose_name_plural = "Permisos"
        ordering = ["modulo", "entidad", "accion"]

    def __str__(self) -> str:
        return self.codigo


class Role(models.Model):
    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="roles"
    )
    nombre = models.CharField(max_length=80)
    descripcion = models.CharField(max_length=240, blank=True, default="")
    es_sistema = models.BooleanField(default=False)
    permisos = models.ManyToManyField(PermissionCode, blank=True, related_name="roles")
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Rol"
        verbose_name_plural = "Roles"
        unique_together = [("organizacion", "nombre")]
        ordering = ["nombre"]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.organizacion.nombre_corto})"


class Department(models.Model):
    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="departamentos"
    )
    nombre = models.CharField(max_length=100)
    descripcion = models.CharField(max_length=240, blank=True, default="")
    color = models.CharField(max_length=7, default="#0d9488", validators=[HEX_COLOR_VALIDATOR])
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Área / Departamento"
        verbose_name_plural = "Áreas / Departamentos"
        unique_together = [("organizacion", "nombre")]
        ordering = ["nombre"]

    def __str__(self) -> str:
        return self.nombre


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields):
        if not email:
            raise ValueError("El correo electrónico es obligatorio.")
        email = self.normalize_email(email)
        extra_fields.setdefault("username", email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    email = models.EmailField("Correo electrónico", unique=True)
    nombre_completo = models.CharField(max_length=160, blank=True, default="")
    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="usuarios",
        null=True,
        blank=True,
    )
    rol = models.ForeignKey(
        Role,
        on_delete=models.SET_NULL,
        related_name="usuarios",
        null=True,
        blank=True,
    )
    departamentos = models.ManyToManyField(Department, blank=True, related_name="usuarios")
    avatar = models.ImageField(upload_to=org_avatar_upload_to, blank=True, null=True)
    telefono = models.CharField(max_length=30, blank=True, default="")
    firma_chat = models.CharField(max_length=120, blank=True, default="")
    en_servicio = models.BooleanField(default=True)
    requiere_2fa = models.BooleanField(default=False)
    intentos_fallidos_login = models.PositiveSmallIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)
    ultimo_cambio_password = models.DateTimeField(null=True, blank=True)
    debe_cambiar_password = models.BooleanField(default=False)
    google_sub = models.CharField(
        "ID de Google",
        max_length=255,
        unique=True,
        null=True,
        blank=True,
        db_index=True,
    )
    google_email = models.EmailField("Correo de Google", blank=True, default="")
    google_vinculado_en = models.DateTimeField("Google vinculado en", null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    history = HistoricalRecords()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    class Meta:
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"
        ordering = ["nombre_completo", "email"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(organizacion__isnull=False) | models.Q(is_superuser=True),
                name="user_sin_organizacion_solo_superuser",
            ),
        ]

    @property
    def es_admin_plataforma(self) -> bool:
        return bool(self.is_superuser and self.organizacion_id is None)

    def clean(self):
        super().clean()
        if self.organizacion_id is None and not self.is_superuser:
            raise ValidationError(
                {
                    "organizacion": (
                        "Un usuario sin organización solo puede ser administrador de plataforma "
                        "(is_superuser=True)."
                    )
                }
            )

    def get_permisos_codigos(self) -> list[str]:
        if self.es_admin_plataforma:
            return list(PermissionCode.objects.values_list("codigo", flat=True))
        if self.is_superuser:
            return [
                c
                for c in PermissionCode.objects.values_list("codigo", flat=True)
                if not is_platform_only_permission(c)
            ]
        if not self.rol_id:
            return []
        return [
            c
            for c in self.rol.permisos.values_list("codigo", flat=True)
            if not is_platform_only_permission(c)
        ]

    def has_perm_code(self, codigo: str) -> bool:
        if is_platform_only_permission(codigo):
            return self.es_admin_plataforma
        if self.is_superuser:
            return True
        if not self.rol_id:
            return False
        return self.rol.permisos.filter(codigo=codigo).exists()

    def __str__(self) -> str:
        return self.nombre_completo or self.email


class SecurityAuditLog(models.Model):
    """Bitácora inmutable de eventos de seguridad y acciones administrativas."""

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="audit_logs",
        null=True,
        blank=True,
    )
    usuario = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
        null=True,
        blank=True,
    )
    email_referencia = models.EmailField(blank=True, default="")
    evento = models.CharField(max_length=60, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True, default="")
    exito = models.BooleanField(default=True)
    detalle = models.JSONField(default=dict, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Registro de Auditoría"
        verbose_name_plural = "Bitácora de Auditoría"
        ordering = ["-creado_en"]

    def __str__(self) -> str:
        return f"[{self.evento}] {self.email_referencia or self.usuario_id}"
