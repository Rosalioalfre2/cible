from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from apps.contacts.models import (
    AlliedOrganization,
    Contact,
    ContactTag,
    CustomFieldDefinition,
    HabeasDataRecord,
    HabeasDataRequest,
)


@admin.register(AlliedOrganization)
class AlliedOrganizationAdmin(SimpleHistoryAdmin):
    list_display = ("nombre", "siglas", "tipo", "ciudad", "organizacion", "activo")
    list_filter = ("organizacion", "tipo", "activo")
    search_fields = ("nombre", "siglas", "correo")


@admin.register(ContactTag)
class ContactTagAdmin(admin.ModelAdmin):
    list_display = ("nombre", "color", "organizacion")
    list_filter = ("organizacion",)
    search_fields = ("nombre",)


@admin.register(CustomFieldDefinition)
class CustomFieldDefinitionAdmin(SimpleHistoryAdmin):
    list_display = ("etiqueta", "clave", "entidad", "tipo", "requerido", "orden", "activo")
    list_filter = ("organizacion", "entidad", "tipo", "activo")
    search_fields = ("etiqueta", "clave")


@admin.register(Contact)
class ContactAdmin(SimpleHistoryAdmin):
    list_display = (
        "nombre_completo",
        "correo",
        "telefono",
        "organizacion_aliada",
        "habeas_data_estado",
        "activo",
    )
    list_filter = ("organizacion", "habeas_data_estado", "canal_origen", "activo")
    search_fields = ("nombre_completo", "correo", "telefono", "whatsapp_id")
    filter_horizontal = ("etiquetas",)


@admin.register(HabeasDataRecord)
class HabeasDataRecordAdmin(admin.ModelAdmin):
    list_display = ("contacto", "estado", "canal", "registrado_por", "creado_en")
    list_filter = ("organizacion", "estado", "canal")
    search_fields = ("contacto__nombre_completo", "fuente")
    readonly_fields = (
        "organizacion",
        "contacto",
        "estado",
        "canal",
        "fuente",
        "evidencia",
        "registrado_por",
        "ip",
        "creado_en",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(HabeasDataRequest)
class HabeasDataRequestAdmin(SimpleHistoryAdmin):
    list_display = (
        "codigo",
        "tipo",
        "estado",
        "contacto_resumen",
        "fecha_limite",
        "organizacion",
        "creado_en",
    )
    list_filter = ("organizacion", "tipo", "estado")
    search_fields = ("codigo", "contacto_resumen", "solicitante_nombre", "motivo")
