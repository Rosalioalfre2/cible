from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("flujos", views.FlowViewSet, basename="flujos")
router.register("ejecuciones", views.FlowRunViewSet, basename="flujos-ejecuciones")

urlpatterns = [
    path("catalogo/", views.CatalogoView.as_view(), name="flujos-catalogo"),
    path("procesar-evento/", views.ProcesarEventoView.as_view(), name="flujos-procesar-evento"),
    path("", include(router.urls)),
]
