from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.crm.views import (
    ActivityTypeViewSet,
    BoardStageViewSet,
    BoardViewSet,
    CaseActivityViewSet,
    CaseNoteViewSet,
    CaseViewSet,
)

router = DefaultRouter()
router.register("tableros", BoardViewSet, basename="tableros")
router.register("etapas", BoardStageViewSet, basename="etapas")
router.register("tipos-actividad", ActivityTypeViewSet, basename="tipos-actividad")
router.register("casos", CaseViewSet, basename="casos")
router.register("actividades", CaseActivityViewSet, basename="actividades")
router.register("notas", CaseNoteViewSet, basename="notas-caso")

urlpatterns = [
    path("", include(router.urls)),
]
