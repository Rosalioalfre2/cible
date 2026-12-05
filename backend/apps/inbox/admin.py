from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from apps.inbox.models import ACDRule, Conversation, InternalNote, Message, QuickReply, SLAPolicy


@admin.register(SLAPolicy)
class SLAPolicyAdmin(SimpleHistoryAdmin):
    list_display = (
        "id",
        "nombre",
        "organizacion",
        "departamento",
        "tipo_canal",
        "primera_respuesta_minutos",
        "resolucion_minutos",
        "es_default",
        "activo",
    )
    list_filter = ("tipo_canal", "es_default", "activo", "organizacion")


@admin.register(ACDRule)
class ACDRuleAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "nombre",
        "organizacion",
        "estrategia",
        "departamento",
        "canal",
        "max_conversaciones_por_asesor",
        "activo",
    )
    list_filter = ("estrategia", "activo", "organizacion")


@admin.register(Conversation)
class ConversationAdmin(SimpleHistoryAdmin):
    list_display = (
        "id",
        "contacto_nombre",
        "canal",
        "estado",
        "prioridad",
        "asignado_a",
        "bot_pausado",
        "sla_incumplido",
        "ultimo_mensaje_en",
    )
    list_filter = ("estado", "prioridad", "bot_pausado", "sla_incumplido", "organizacion")
    search_fields = ("contacto_nombre", "contacto_external_id", "contacto_telefono", "asunto")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "conversacion", "direccion", "tipo", "estado_entrega", "es_bot", "creado_en")
    list_filter = ("direccion", "tipo", "estado_entrega", "es_bot")
    search_fields = ("contenido", "external_message_id")


@admin.register(InternalNote)
class InternalNoteAdmin(admin.ModelAdmin):
    list_display = ("id", "conversacion", "autor", "creado_en")


@admin.register(QuickReply)
class QuickReplyAdmin(admin.ModelAdmin):
    list_display = ("id", "atajo", "titulo", "categoria", "organizacion", "activo", "usos_count")
    list_filter = ("categoria", "activo", "organizacion")
    search_fields = ("atajo", "titulo", "contenido")
