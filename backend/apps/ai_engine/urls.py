from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("proveedores", views.AIProviderViewSet, basename="ia-proveedores")
router.register("rutas", views.AITaskRouteViewSet, basename="ia-rutas")
router.register("prompts", views.AIPromptViewSet, basename="ia-prompts")
router.register("uso", views.AIUsageViewSet, basename="ia-uso")
router.register("conocimiento", views.KnowledgeDocumentViewSet, basename="ia-conocimiento")
router.register("reportes", views.AIReportViewSet, basename="ia-reportes")

urlpatterns = [
    path("funciones/", views.FuncionesView.as_view(), name="ia-funciones"),
    path("consumo/", views.ConsumoView.as_view(), name="ia-consumo"),
    path("simulador/", views.SimuladorView.as_view(), name="ia-simulador"),
    path("transcribir/", views.TranscribirView.as_view(), name="ia-transcribir"),
    path("ocr/", views.OcrView.as_view(), name="ia-ocr"),
    path("conversaciones/<int:pk>/sugerencias/", views.SugerirRespuestasView.as_view(),
         name="ia-sugerencias"),
    path("conversaciones/<int:pk>/resumen/", views.ResumirConversacionView.as_view(),
         name="ia-resumen"),
    path("", include(router.urls)),
]
