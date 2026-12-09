from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.campaigns import views

router = DefaultRouter()
router.register("plantillas", views.TemplateViewSet, basename="plantillas-meta")
router.register("campanas", views.CampaignViewSet, basename="campanas")
router.register("secuencias", views.SequenceViewSet, basename="secuencias")
router.register("zonas-horarias", views.ZonaHorariaReglaViewSet, basename="zonas-horarias")
router.register("csat", views.CsatViewSet, basename="csat")

urlpatterns = [
    path("configuracion/", views.ConfigView.as_view(), name="campanas-config"),
    path("csat/configuracion/", views.CsatConfigView.as_view(), name="csat-config"),
    path("reportes/sla/", views.ReporteSLAView.as_view(), name="reporte-sla"),
    path("reportes/tiempos-respuesta/", views.ReporteTiemposView.as_view(), name="reporte-tiempos"),
    path("reportes/csat/", views.ReporteCsatView.as_view(), name="reporte-csat"),
    path("reportes/encuestas-tendencia/", views.TendenciaEncuestasView.as_view(), name="reporte-encuestas-tendencia"),
    path("", include(router.urls)),
]
