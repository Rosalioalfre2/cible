from django.conf import settings
from django.contrib import admin
from django.http import HttpResponseForbidden
from django.urls import include, path, re_path
from django.views.static import serve
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.backup_views import BackupStatusView
from apps.core.storage import is_private_media_path


def _serve_public_media(request, path: str):
    """Sirve archivos públicos en DEBUG bloqueando adjuntos privados de inbox/correo."""
    if is_private_media_path(path):
        return HttpResponseForbidden(
            "Adjunto privado: accede a través del endpoint autenticado /api/inbox/adjuntos/."
        )
    return serve(request, path, document_root=settings.MEDIA_ROOT)


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/core/respaldos/", BackupStatusView.as_view(), name="core-respaldos-estado"),
    path("api/core/", include("apps.core.urls")),
    path("api/plataforma/", include("apps.core.platform_urls")),
    path("api/contacts/", include("apps.contacts.urls")),
    path("api/crm/", include("apps.crm.urls")),
    path("api/ia/", include("apps.ai_engine.urls")),
    path("api/flujos/", include("apps.flows.urls")),
    path("api/channels/", include("apps.channels.urls")),
    path("api/inbox/", include("apps.inbox.urls")),
    path("api/campanas/", include("apps.campaigns.urls")),
    path("api/social/", include("apps.social.urls")),
    path("api/importacion/", include("apps.importacion.urls")),
]

if settings.DEBUG:
    media_prefix = settings.MEDIA_URL.lstrip("/")
    urlpatterns += [re_path(rf"^{media_prefix}(?P<path>.*)$", _serve_public_media)]
