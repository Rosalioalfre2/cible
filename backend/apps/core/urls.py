from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.core.views import (
    ChangePasswordView,
    DepartmentViewSet,
    HealthView,
    LoginView,
    LogoutAllSessionsView,
    LogoutView,
    MeView,
    OrganizationConfigView,
    PermissionCatalogView,
    PublicBrandingView,
    RefreshTokenView,
    RoleViewSet,
    SecurityAuditLogViewSet,
    TwoFAConfirmView,
    TwoFADisableView,
    TwoFASetupView,
    UserViewSet,
)

router = DefaultRouter()
router.register("usuarios", UserViewSet, basename="usuarios")
router.register("roles", RoleViewSet, basename="roles")
router.register("departamentos", DepartmentViewSet, basename="departamentos")
router.register("auditoria", SecurityAuditLogViewSet, basename="auditoria")

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("branding/", PublicBrandingView.as_view(), name="public-branding"),
    path("organizacion/", OrganizationConfigView.as_view(), name="organizacion-config"),
    path("permisos/", PermissionCatalogView.as_view(), name="permisos-catalog"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", RefreshTokenView.as_view(), name="auth-refresh"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("auth/logout-all/", LogoutAllSessionsView.as_view(), name="auth-logout-all"),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    path("auth/change-password/", ChangePasswordView.as_view(), name="auth-change-password"),
    path("auth/2fa/setup/", TwoFASetupView.as_view(), name="auth-2fa-setup"),
    path("auth/2fa/confirm/", TwoFAConfirmView.as_view(), name="auth-2fa-confirm"),
    path("auth/2fa/disable/", TwoFADisableView.as_view(), name="auth-2fa-disable"),
    path("", include(router.urls)),
]
