from rest_framework.routers import DefaultRouter

from apps.core.platform_views import OrganizacionPlataformaViewSet

router = DefaultRouter()
router.register("organizaciones", OrganizacionPlataformaViewSet, basename="plataforma-organizaciones")

urlpatterns = router.urls
