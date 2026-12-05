from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.channels.views import (
    ChannelViewSet,
    EmailAccountViewSet,
    EmailPushWebhookView,
    EmailTemplateViewSet,
    EmailUnsubscribeView,
    EvolutionWebhookView,
    MetaWebhookView,
    OutboundCaptureViewSet,
    TelegramWebhookView,
    WebchatWebhookView,
    WebhookEventLogViewSet,
)

router = DefaultRouter()
router.register("canales", ChannelViewSet, basename="canales")
router.register("capturas", OutboundCaptureViewSet, basename="capturas")
router.register("webhook-logs", WebhookEventLogViewSet, basename="webhook-logs")
router.register("correo/cuentas", EmailAccountViewSet, basename="correo-cuentas")
router.register("correo/plantillas", EmailTemplateViewSet, basename="correo-plantillas")

urlpatterns = [
    path("webhooks/meta/", MetaWebhookView.as_view(), name="meta-webhook"),
    path(
        "webhooks/meta/<str:webhook_token>/",
        MetaWebhookView.as_view(),
        name="meta-webhook-by-token",
    ),
    path(
        "webhooks/evolution/<str:webhook_token>/",
        EvolutionWebhookView.as_view(),
        name="evolution-webhook",
    ),
    path(
        "webhooks/webchat/<str:webhook_token>/mensaje/",
        WebchatWebhookView.as_view(),
        name="webchat-webhook-send",
    ),
    path(
        "webhooks/webchat/<str:webhook_token>/mensajes/",
        WebchatWebhookView.as_view(),
        name="webchat-webhook-list",
    ),
    path(
        "webhooks/telegram/<str:webhook_token>/",
        TelegramWebhookView.as_view(),
        name="telegram-webhook",
    ),
    path(
        "webhooks/email/<str:webhook_token>/",
        EmailPushWebhookView.as_view(),
        name="email-push-webhook",
    ),
    path(
        "correo/baja/<str:token>/",
        EmailUnsubscribeView.as_view(),
        name="email-unsubscribe",
    ),
    path("", include(router.urls)),
]
