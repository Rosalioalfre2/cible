from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from apps.core.models import (
    Department,
    Organization,
    OrganizationDomain,
    PermissionCode,
    Role,
    SecurityAuditLog,
    User,
)


def _platform_admin_has_permission(request) -> bool:
    """Restringe Django Admin (/admin/) exclusivamente a administradores de plataforma (D2)."""
    user = getattr(request, "user", None)
    return bool(
        user
        and user.is_authenticated
        and user.is_active
        and user.is_staff
        and getattr(user, "es_admin_plataforma", False)
    )


admin.site.has_permission = _platform_admin_has_permission


class OrganizationDomainInline(admin.TabularInline):
    model = OrganizationDomain
    extra = 0
    fields = ("dominio", "es_principal", "creado_en")
    readonly_fields = ("creado_en",)


@admin.register(Organization)
class OrganizationAdmin(SimpleHistoryAdmin):
    list_display = (
        "nombre",
        "slug",
        "nombre_corto",
        "estado",
        "color_primario",
        "zona_horaria",
        "creado_en",
    )
    list_filter = ("estado",)
    search_fields = ("nombre", "slug", "nombre_corto")
    prepopulated_fields = {"slug": ("nombre",)}
    inlines = [OrganizationDomainInline]


@admin.register(OrganizationDomain)
class OrganizationDomainAdmin(SimpleHistoryAdmin):
    list_display = ("dominio", "organizacion", "es_principal", "creado_en")
    list_filter = ("es_principal", "organizacion")
    search_fields = ("dominio", "organizacion__nombre", "organizacion__slug")


@admin.register(PermissionCode)
class PermissionCodeAdmin(admin.ModelAdmin):
    list_display = ("codigo", "modulo", "entidad", "accion", "descripcion")
    list_filter = ("modulo",)
    search_fields = ("codigo", "descripcion")


@admin.register(Role)
class RoleAdmin(SimpleHistoryAdmin):
    list_display = ("nombre", "organizacion", "es_sistema")
    list_filter = ("organizacion", "es_sistema")
    filter_horizontal = ("permisos",)


@admin.register(Department)
class DepartmentAdmin(SimpleHistoryAdmin):
    list_display = ("nombre", "organizacion", "color", "activo")
    list_filter = ("organizacion", "activo")


@admin.register(User)
class UserAdmin(SimpleHistoryAdmin):
    list_display = (
        "email",
        "nombre_completo",
        "organizacion",
        "rol",
        "is_superuser",
        "es_admin_plataforma_col",
        "is_active",
        "requiere_2fa",
    )
    list_filter = ("organizacion", "rol", "is_superuser", "is_active", "requiere_2fa")
    search_fields = ("email", "google_email", "nombre_completo")

    @admin.display(boolean=True, description="Admin plataforma")
    def es_admin_plataforma_col(self, obj: User) -> bool:
        return obj.es_admin_plataforma


@admin.register(SecurityAuditLog)
class SecurityAuditLogAdmin(admin.ModelAdmin):
    list_display = ("creado_en", "evento", "email_referencia", "ip", "exito")
    list_filter = ("evento", "exito")
    search_fields = ("email_referencia", "ip")
    readonly_fields = (
        "organizacion",
        "usuario",
        "email_referencia",
        "evento",
        "ip",
        "user_agent",
        "exito",
        "detalle",
        "creado_en",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
