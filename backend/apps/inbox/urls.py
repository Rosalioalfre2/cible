from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.inbox.sse import inbox_sse_stream_view
from apps.inbox.views import (
    ACDRuleViewSet,
    ConversationViewSet,
    InboxAttachmentView,
    InboxHealthView,
    QuickReplyViewSet,
    SLAPolicyViewSet,
)

router = DefaultRouter()
router.register("conversaciones", ConversationViewSet, basename="conversaciones")
router.register("respuestas-rapidas", QuickReplyViewSet, basename="respuestas-rapidas")
router.register("sla-policies", SLAPolicyViewSet, basename="sla-policies")
router.register("acd-rules", ACDRuleViewSet, basename="acd-rules")

urlpatterns = [
    path("health/", InboxHealthView.as_view(), name="inbox-health"),
    path("stream/", inbox_sse_stream_view, name="inbox-sse-stream"),
    path("adjuntos/<int:mensaje_id>/", InboxAttachmentView.as_view(), name="inbox-adjunto"),
    path("", include(router.urls)),
]
