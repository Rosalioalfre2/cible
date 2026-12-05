from rest_framework.routers import DefaultRouter

from apps.social import views

router = DefaultRouter()
router.register("comentarios", views.CommentViewSet, basename="comentarios")
router.register("reglas", views.CommentRuleViewSet, basename="reglas-comentario")
router.register("publicaciones", views.ScheduledPostViewSet, basename="publicaciones")

urlpatterns = router.urls
