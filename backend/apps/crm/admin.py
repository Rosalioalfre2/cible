from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from apps.crm.models import (
    ActivityType,
    Board,
    BoardStage,
    Case,
    CaseActivity,
    CaseDerivation,
    CaseNote,
)


@admin.register(Board)
class BoardAdmin(SimpleHistoryAdmin):
    list_display = ("nombre", "organizacion", "es_predeterminado", "activo")
    list_filter = ("organizacion", "activo")


@admin.register(BoardStage)
class BoardStageAdmin(SimpleHistoryAdmin):
    list_display = ("nombre", "tablero", "orden", "es_inicial", "es_cierre_exitoso", "activo")
    list_filter = ("tablero", "activo")


@admin.register(ActivityType)
class ActivityTypeAdmin(admin.ModelAdmin):
    list_display = ("nombre", "organizacion", "dias_defecto", "orden", "activo")
    list_filter = ("organizacion", "activo")


@admin.register(Case)
class CaseAdmin(SimpleHistoryAdmin):
    list_display = ("codigo", "titulo", "tablero", "etapa", "contacto", "departamento", "prioridad")
    list_filter = ("organizacion", "tablero", "etapa", "prioridad", "departamento")
    search_fields = ("codigo", "titulo", "contacto__nombre_completo")


@admin.register(CaseActivity)
class CaseActivityAdmin(SimpleHistoryAdmin):
    list_display = ("resumen", "caso", "tipo", "fecha_vencimiento", "estado", "asignado_a")
    list_filter = ("organizacion", "tipo", "estado")


@admin.register(CaseNote)
class CaseNoteAdmin(SimpleHistoryAdmin):
    list_display = ("caso", "tipo", "autor", "creado_en")
    list_filter = ("organizacion", "tipo")


@admin.register(CaseDerivation)
class CaseDerivationAdmin(admin.ModelAdmin):
    list_display = (
        "caso",
        "departamento_origen",
        "departamento_destino",
        "derivado_por",
        "creado_en",
    )
    list_filter = ("organizacion", "departamento_destino")
