from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from apps.channels.models import (
    Channel,
    EmailAccount,
    EmailTemplate,
    OutboundCapture,
    WebhookEventLog,
)


@admin.register(Channel)
class ChannelAdmin(SimpleHistoryAdmin):
    list_display = ("id", "nombre", "tipo", "estado", "activo", "organizacion", "ultimo_webhook_en")
    list_filter = ("tipo", "estado", "activo", "organizacion")
    search_fields = ("nombre", "external_id", "numero_telefono", "nombre_cuenta")
    readonly_fields = ("webhook_public_token", "ultimo_webhook_en", "creado_en", "actualizado_en")


@admin.register(OutboundCapture)
class OutboundCaptureAdmin(admin.ModelAdmin):
    list_display = ("id", "canal", "modo", "destinatario", "tipo_mensaje", "estado", "creado_en")
    list_filter = ("modo", "estado", "tipo_mensaje")
    search_fields = ("destinatario", "external_message_id")


@admin.register(WebhookEventLog)
class WebhookEventLogAdmin(admin.ModelAdmin):
    list_display = ("id", "proveedor", "canal", "tipo_evento", "firma_valida", "procesado", "recibido_en")
    list_filter = ("proveedor", "firma_valida", "procesado")
    search_fields = ("evento_externo_id", "tipo_evento")


@admin.register(EmailAccount)
class EmailAccountAdmin(SimpleHistoryAdmin):
    list_display = (
        "id",
        "direccion_correo",
        "proveedor",
        "estado",
        "activo",
        "last_uid",
        "ultimo_sync_en",
        "organizacion",
    )
    list_filter = ("proveedor", "estado", "activo", "organizacion")
    search_fields = ("direccion_correo", "imap_host", "smtp_host", "usuario")
    readonly_fields = ("last_uid", "ultimo_sync_en", "creado_en", "actualizado_en")


@admin.register(EmailTemplate)
class EmailTemplateAdmin(SimpleHistoryAdmin):
    list_display = ("id", "nombre", "asunto", "departamento", "activo", "organizacion")
    list_filter = ("activo", "organizacion", "departamento")
    search_fields = ("nombre", "asunto")
