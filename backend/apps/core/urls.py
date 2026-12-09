from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.core.views import (
    AuthProvidersView,
    ChangePasswordView,
    DepartmentViewSet,
    GoogleAuthCallbackView,
    GoogleAuthStartView,
    GoogleAuthVerify2FAView,
    GoogleLinkConfirmView,
    GoogleLinkStartView,
    GoogleUnlinkView,
    HealthView,
    LoginView,
    LogoutAllSessionsView,
    LogoutView,
    MeView,
    OrganizationConfigView,
    OrganizationExportView,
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
    path("organizacion/exportar/", OrganizationExportView.as_view(), name="organizacion-exportar"),
    path("permisos/", PermissionCatalogView.as_view(), name="permisos-catalog"),
    path("auth/providers/", AuthProvidersView.as_view(), name="auth-providers"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/google/start/", GoogleAuthStartView.as_view(), name="auth-google-start"),
    path("auth/google/callback/", GoogleAuthCallbackView.as_view(), name="auth-google-callback"),
    path(
        "auth/google/verify-2fa/",
        GoogleAuthVerify2FAView.as_view(),
        name="auth-google-verify-2fa",
    ),
    path("auth/google/link/start/", GoogleLinkStartView.as_view(), name="auth-google-link-start"),
    path(
        "auth/google/link/confirm/",
        GoogleLinkConfirmView.as_view(),
        name="auth-google-link-confirm",
    ),
    path("auth/google/unlink/", GoogleUnlinkView.as_view(), name="auth-google-unlink"),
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
