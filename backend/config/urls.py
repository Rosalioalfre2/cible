from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.backup_views import BackupStatusView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/core/respaldos/", BackupStatusView.as_view(), name="core-respaldos-estado"),
    path("api/core/", include("apps.core.urls")),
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
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
