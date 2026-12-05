from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from apps.core.models import Department, Organization, PermissionCode, Role, SecurityAuditLog, User


@admin.register(Organization)
class OrganizationAdmin(SimpleHistoryAdmin):
    list_display = ("nombre", "nombre_corto", "color_primario", "zona_horaria", "activo")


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
    list_display = ("email", "nombre_completo", "organizacion", "rol", "is_active", "requiere_2fa")
    list_filter = ("organizacion", "rol", "is_active", "requiere_2fa")
    search_fields = ("email", "nombre_completo")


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
