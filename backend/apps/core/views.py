import base64
from datetime import timedelta
from io import BytesIO

import qrcode
from django.conf import settings
from django.db import connection
from django.db.models import Count, Q
from django.http import FileResponse
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.audit import registrar_evento_seguridad
from apps.core.authentication import emitir_refresh_token
from apps.core.exportacion import exportar_organizacion_zip
from apps.core.google_auth import (
    GoogleAuthError,
    consume_oauth_state,
    create_2fa_challenge,
    create_oauth_authorization,
    delete_2fa_challenge,
    exchange_code_for_identity,
    get_2fa_challenge,
    is_google_oauth_enabled,
    record_2fa_challenge_failure,
)
from apps.core.health import estado_ia, estado_worker
from apps.core.models import (
    Department,
    Organization,
    OrganizationDomain,
    PermissionCode,
    Role,
    SecurityAuditLog,
    User,
)
from apps.core.permissions import (
    HasActiveOrganization,
    HasPermissionCode,
    is_platform_only_permission,
    require_permission,
)
from apps.core.serializers import (
    AuthProvidersSerializer,
    ChangePasswordSerializer,
    DepartmentSerializer,
    GoogleAuthCallbackRequestSerializer,
    GoogleAuthStartRequestSerializer,
    GoogleAuthStartResponseSerializer,
    GoogleLoginResponseSerializer,
    GoogleVerify2FARequestSerializer,
    HealthSerializer,
    LoginRequestSerializer,
    LoginResponseSerializer,
    LogoutRequestSerializer,
    MeSerializer,
    OrganizationSerializer,
    PermissionCodeSerializer,
    PublicBrandingSerializer,
    RefreshRequestSerializer,
    RoleSerializer,
    SecurityAuditLogSerializer,
    TwoFACodeSerializer,
    TwoFASetupResponseSerializer,
    UserSerializer,
)
from apps.core.throttles import LoginRateThrottle
from apps.core.viewsets import (
    OrgScopedAPIView,
    OrgScopedModelViewSet,
    OrgScopedReadOnlyModelViewSet,
)

MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15


def _revoke_all_user_tokens(user: User) -> int:
    count = 0
    for token in OutstandingToken.objects.filter(user=user):
        _, created = BlacklistedToken.objects.get_or_create(token=token)
        if created:
            count += 1
    return count


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(responses=HealthSerializer, tags=["Sistema"])
    def get(self, request):
        db_status = "ok"
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        except Exception:
            db_status = "error"
        worker = estado_worker() if db_status == "ok" else {"estado": "no_disponible"}
        ia = estado_ia() if db_status == "ok" else {"estado": "no_disponible"}
        sano = db_status == "ok" and worker["estado"] != "error"
        return Response(
            {
                "status": "ok" if sano else "degraded",
                "app_env": settings.APP_ENV,
                "outbound_mode": settings.OUTBOUND_MODE,
                "database": db_status,
                "worker": worker,
                "ia": ia,
            }
        )


def _resolver_organizacion_publica(request) -> Organization | None:
    """Organización por Host (OrganizationDomain); `?slug=` solo como respaldo si el host no tiene dominio."""
    host = request.get_host().split(":")[0].lower()
    dominio = OrganizationDomain.objects.select_related("organizacion").filter(dominio=host).first()
    if dominio:
        return dominio.organizacion
    slug = (request.query_params.get("slug") or "").strip().lower()
    if slug:
        return Organization.objects.filter(slug=slug).first()
    return None


class PublicBrandingView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        responses=PublicBrandingSerializer,
        parameters=[
            OpenApiParameter(
                "slug",
                str,
                required=False,
                description="Respaldo para desarrollo: se usa solo si el host no tiene dominio registrado.",
            )
        ],
        tags=["Marca"],
    )
    def get(self, request):
        org = _resolver_organizacion_publica(request)
        if org is None:
            raise NotFound("No existe una organización para este dominio.")
        serializer = PublicBrandingSerializer(org, context={"request": request})
        return Response(serializer.data)


class OrganizationExportView(OrgScopedAPIView):
    """Descarga un ZIP de CSV con contactos, conversaciones y mensajes de la organización."""

    permission_classes = [
        IsAuthenticated,
        HasActiveOrganization,
        require_permission("core:organizacion:exportar"),
    ]

    @extend_schema(responses={(200, "application/zip"): OpenApiTypes.BINARY}, tags=["Marca"])
    def get(self, request):
        org = request.user.organizacion
        archivo = exportar_organizacion_zip(org)
        registrar_evento_seguridad(request, evento="ORG_EXPORT", organizacion=org)
        nombre = f"{org.slug}-{timezone.localdate():%Y%m%d}.zip"
        return FileResponse(archivo, as_attachment=True, filename=nombre, content_type="application/zip")


class OrganizationConfigView(OrgScopedAPIView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [
                IsAuthenticated(),
                HasActiveOrganization(),
                require_permission("core:marca:ver")(),
            ]
        return [
            IsAuthenticated(),
            HasActiveOrganization(),
            require_permission("core:marca:editar")(),
        ]

    def _get_org(self, request) -> Organization:
        if not request.user.organizacion_id:
            raise PermissionDenied("Tu cuenta no está asociada a una organización.")
        org = request.user.organizacion
        if not org or not org.activo:
            raise PermissionDenied(
                "Tu organización se encuentra suspendida. Contacta al administrador de la plataforma."
            )
        return org

    @extend_schema(responses=OrganizationSerializer, tags=["Marca"])
    def get(self, request):
        org = self._get_org(request)
        return Response(OrganizationSerializer(org, context={"request": request}).data)

    @extend_schema(
        request=OrganizationSerializer,
        responses=OrganizationSerializer,
        tags=["Marca"],
    )
    def patch(self, request):
        org = self._get_org(request)
        serializer = OrganizationSerializer(
            org, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        registrar_evento_seguridad(
            request,
            evento="BRANDING_UPDATED",
            organizacion=org,
            detalle={"campos": sorted(list(request.data.keys()))},
        )
        return Response(serializer.data)


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(
        request=LoginRequestSerializer,
        responses=LoginResponseSerializer,
        tags=["Autenticación"],
    )
    def post(self, request):
        serializer = LoginRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower().strip()
        password = serializer.validated_data["password"]
        totp_code = (serializer.validated_data.get("totp_code") or "").strip()

        user = User.objects.select_related("organizacion", "rol").filter(email=email).first()
        if not user or not user.is_active:
            registrar_evento_seguridad(
                request,
                evento="LOGIN_FAIL",
                email_referencia=email,
                exito=False,
                detalle={"motivo": "credenciales_invalidas"},
            )
            return Response(
                {"detail": "Correo o contraseña incorrectos.", "errors": {}},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        now = timezone.now()
        if user.bloqueado_hasta and user.bloqueado_hasta > now:
            mins = max(1, int((user.bloqueado_hasta - now).total_seconds() // 60) + 1)
            registrar_evento_seguridad(
                request,
                evento="LOGIN_LOCKED",
                usuario=user,
                exito=False,
                detalle={"minutos_restantes": mins},
            )
            return Response(
                {
                    "detail": f"Cuenta bloqueada temporalmente por intentos fallidos. Intenta nuevamente en {mins} minutos.",
                    "errors": {},
                },
                status=status.HTTP_423_LOCKED,
            )

        if not user.check_password(password):
            user.intentos_fallidos_login += 1
            if user.intentos_fallidos_login >= MAX_LOGIN_ATTEMPTS:
                user.bloqueado_hasta = now + timedelta(minutes=LOCKOUT_MINUTES)
                user.intentos_fallidos_login = 0
            user.save(update_fields=["intentos_fallidos_login", "bloqueado_hasta"])
            registrar_evento_seguridad(
                request,
                evento="LOGIN_FAIL",
                usuario=user,
                exito=False,
                detalle={"bloqueado": bool(user.bloqueado_hasta and user.bloqueado_hasta > now)},
            )
            return Response(
                {"detail": "Correo o contraseña incorrectos.", "errors": {}},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if user.organizacion_id and not user.organizacion.activo:
            registrar_evento_seguridad(
                request,
                evento="LOGIN_ORG_SUSPENDED",
                usuario=user,
                organizacion=user.organizacion,
                exito=False,
                detalle={"motivo": "organizacion_suspendida"},
            )
            return Response(
                {
                    "detail": (
                        "Tu organización se encuentra suspendida. "
                        "Contacta al administrador de la plataforma."
                    ),
                    "errors": {},
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        # Verificar 2FA si tiene dispositivo TOTP confirmado
        totp_device = TOTPDevice.objects.filter(user=user, confirmed=True).first()
        if totp_device:
            if not totp_code:
                return Response(
                    {"requires_2fa": True},
                    status=status.HTTP_200_OK,
                )
            if not totp_device.verify_token(totp_code):
                registrar_evento_seguridad(
                    request,
                    evento="LOGIN_2FA_FAIL",
                    usuario=user,
                    exito=False,
                )
                return Response(
                    {"detail": "Código de verificación 2FA inválido.", "errors": {}},
                    status=status.HTTP_401_UNAUTHORIZED,
                )

        # Éxito: limpiar intentos fallidos y emitir JWT
        user.intentos_fallidos_login = 0
        user.bloqueado_hasta = None
        user.last_login = now
        user.save(update_fields=["intentos_fallidos_login", "bloqueado_hasta", "last_login"])

        refresh = emitir_refresh_token(user)
        registrar_evento_seguridad(
            request,
            evento="LOGIN_OK",
            usuario=user,
            detalle={"con_2fa": bool(totp_device)},
        )
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "requires_2fa": False,
                "user": MeSerializer(user, context={"request": request}).data,
            }
        )


def _finalizar_login_google(
    request,
    *,
    user: User,
    google_sub: str,
    google_email: str,
    should_link: bool,
    con_2fa: bool,
) -> Response:
    now = timezone.now()
    update_fields = ["intentos_fallidos_login", "bloqueado_hasta", "last_login"]
    user.intentos_fallidos_login = 0
    user.bloqueado_hasta = None
    user.last_login = now

    if should_link:
        if User.objects.filter(google_sub=google_sub).exclude(pk=user.pk).exists():
            return Response(
                {
                    "detail": "Esta cuenta de Google ya está vinculada a otro usuario.",
                    "errors": {},
                },
                status=status.HTTP_409_CONFLICT,
            )
        user.google_sub = google_sub
        user.google_email = google_email
        user.google_vinculado_en = now
        update_fields.extend(["google_sub", "google_email", "google_vinculado_en"])
    elif user.google_email != google_email:
        user.google_email = google_email
        update_fields.append("google_email")

    user.save(update_fields=update_fields)
    refresh = emitir_refresh_token(user)
    registrar_evento_seguridad(
        request,
        evento="LOGIN_GOOGLE_OK",
        usuario=user,
        detalle={
            "con_2fa": con_2fa,
            "vinculado_automaticamente": should_link,
            "google_email": google_email,
        },
    )
    return Response(
        {
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "requires_2fa": False,
            "user": MeSerializer(user, context={"request": request}).data,
        }
    )


class AuthProvidersView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(responses=AuthProvidersSerializer, tags=["Autenticación"])
    def get(self, request):
        return Response({"google_enabled": is_google_oauth_enabled()})


class GoogleAuthStartView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(
        request=GoogleAuthStartRequestSerializer,
        responses=GoogleAuthStartResponseSerializer,
        tags=["Autenticación"],
    )
    def post(self, request):
        serializer = GoogleAuthStartRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            url, _ = create_oauth_authorization(
                purpose="login",
                redirect_uri=serializer.validated_data.get("redirect_uri"),
            )
        except GoogleAuthError as exc:
            return Response({"detail": exc.message, "errors": {}}, status=exc.status_code)
        return Response({"authorization_url": url})


class GoogleAuthCallbackView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(
        request=GoogleAuthCallbackRequestSerializer,
        responses=GoogleLoginResponseSerializer,
        tags=["Autenticación"],
    )
    def post(self, request):
        serializer = GoogleAuthCallbackRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            state_data = consume_oauth_state(
                serializer.validated_data["state"],
                expected_purpose="login",
            )
            identity = exchange_code_for_identity(
                code=serializer.validated_data["code"],
                redirect_uri=state_data["redirect_uri"],
                code_verifier=state_data["code_verifier"],
                expected_nonce=state_data["nonce"],
            )
        except GoogleAuthError as exc:
            registrar_evento_seguridad(
                request,
                evento="LOGIN_GOOGLE_FAIL",
                exito=False,
                detalle={"motivo": exc.reason},
            )
            return Response({"detail": exc.message, "errors": {}}, status=exc.status_code)

        user = (
            User.objects.select_related("organizacion", "rol")
            .filter(google_sub=identity.sub)
            .first()
        )
        matched_by_email = False
        if not user:
            user = (
                User.objects.select_related("organizacion", "rol")
                .filter(email__iexact=identity.email)
                .first()
            )
            matched_by_email = user is not None

        if not user or not user.is_active:
            registrar_evento_seguridad(
                request,
                evento="LOGIN_GOOGLE_FAIL",
                usuario=user if user else None,
                email_referencia=identity.email,
                exito=False,
                detalle={"motivo": "usuario_inactivo" if user else "usuario_no_registrado"},
            )
            return Response(
                {
                    "detail": (
                        "Tu cuenta de Google no tiene acceso habilitado en Cible. "
                        "Solicita acceso a un administrador."
                    ),
                    "errors": {},
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        if matched_by_email and user.google_sub and user.google_sub != identity.sub:
            registrar_evento_seguridad(
                request,
                evento="LOGIN_GOOGLE_FAIL",
                usuario=user,
                email_referencia=identity.email,
                exito=False,
                detalle={"motivo": "google_sub_distinto"},
            )
            return Response(
                {
                    "detail": (
                        "Este usuario ya tiene vinculada otra cuenta de Google. "
                        "Inicia sesión con esa cuenta o contacta a un administrador."
                    ),
                    "errors": {},
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        now = timezone.now()
        if user.bloqueado_hasta and user.bloqueado_hasta > now:
            mins = max(1, int((user.bloqueado_hasta - now).total_seconds() // 60) + 1)
            registrar_evento_seguridad(
                request,
                evento="LOGIN_GOOGLE_LOCKED",
                usuario=user,
                exito=False,
                detalle={"minutos_restantes": mins},
            )
            return Response(
                {
                    "detail": (
                        "Cuenta bloqueada temporalmente por intentos fallidos. "
                        f"Intenta nuevamente en {mins} minutos."
                    ),
                    "errors": {},
                },
                status=status.HTTP_423_LOCKED,
            )

        if user.organizacion_id and not user.organizacion.activo:
            registrar_evento_seguridad(
                request,
                evento="LOGIN_GOOGLE_ORG_SUSPENDED",
                usuario=user,
                organizacion=user.organizacion,
                exito=False,
                detalle={"motivo": "organizacion_suspendida"},
            )
            return Response(
                {
                    "detail": (
                        "Tu organización se encuentra suspendida. "
                        "Contacta al administrador de la plataforma."
                    ),
                    "errors": {},
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        should_link = not bool(user.google_sub)
        totp_device = TOTPDevice.objects.filter(user=user, confirmed=True).first()
        if totp_device:
            challenge_token = create_2fa_challenge(
                user_id=user.id,
                google_sub=identity.sub,
                google_email=identity.email,
                should_link=should_link,
            )
            return Response(
                {"requires_2fa": True, "challenge_token": challenge_token},
                status=status.HTTP_200_OK,
            )

        return _finalizar_login_google(
            request,
            user=user,
            google_sub=identity.sub,
            google_email=identity.email,
            should_link=should_link,
            con_2fa=False,
        )


class GoogleAuthVerify2FAView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginRateThrottle]

    @extend_schema(
        request=GoogleVerify2FARequestSerializer,
        responses=LoginResponseSerializer,
        tags=["Autenticación"],
    )
    def post(self, request):
        serializer = GoogleVerify2FARequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        challenge_token = serializer.validated_data["challenge_token"]
        totp_code = serializer.validated_data["totp_code"].strip()

        challenge = get_2fa_challenge(challenge_token)
        if not challenge:
            return Response(
                {
                    "detail": "La verificación 2FA expiró o no es válida. Inicia sesión con Google nuevamente.",
                    "errors": {},
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        user = (
            User.objects.select_related("organizacion", "rol")
            .filter(id=challenge.get("user_id"), is_active=True)
            .first()
        )
        if not user:
            delete_2fa_challenge(challenge_token)
            return Response(
                {"detail": "Tu cuenta no está activa.", "errors": {}},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        now = timezone.now()
        if user.bloqueado_hasta and user.bloqueado_hasta > now:
            mins = max(1, int((user.bloqueado_hasta - now).total_seconds() // 60) + 1)
            delete_2fa_challenge(challenge_token)
            return Response(
                {
                    "detail": (
                        "Cuenta bloqueada temporalmente por intentos fallidos. "
                        f"Intenta nuevamente en {mins} minutos."
                    ),
                    "errors": {},
                },
                status=status.HTTP_423_LOCKED,
            )

        if user.organizacion_id and not user.organizacion.activo:
            delete_2fa_challenge(challenge_token)
            return Response(
                {
                    "detail": (
                        "Tu organización se encuentra suspendida. "
                        "Contacta al administrador de la plataforma."
                    ),
                    "errors": {},
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        totp_device = TOTPDevice.objects.filter(user=user, confirmed=True).first()
        if not totp_device or not totp_device.verify_token(totp_code):
            exhausted = record_2fa_challenge_failure(challenge_token, challenge)
            registrar_evento_seguridad(
                request,
                evento="LOGIN_GOOGLE_2FA_FAIL",
                usuario=user,
                exito=False,
                detalle={"reto_agotado": exhausted},
            )
            msg = (
                "Demasiados intentos de código 2FA. Inicia sesión con Google nuevamente."
                if exhausted
                else "Código de verificación 2FA inválido."
            )
            return Response({"detail": msg, "errors": {}}, status=status.HTTP_401_UNAUTHORIZED)

        delete_2fa_challenge(challenge_token)
        return _finalizar_login_google(
            request,
            user=user,
            google_sub=str(challenge["google_sub"]),
            google_email=str(challenge["google_email"]),
            should_link=bool(challenge.get("should_link")),
            con_2fa=True,
        )


class GoogleLinkStartView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=GoogleAuthStartRequestSerializer,
        responses=GoogleAuthStartResponseSerializer,
        tags=["Autenticación"],
    )
    def post(self, request):
        serializer = GoogleAuthStartRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            url, _ = create_oauth_authorization(
                purpose="link",
                redirect_uri=serializer.validated_data.get("redirect_uri"),
                user_id=request.user.id,
            )
        except GoogleAuthError as exc:
            return Response({"detail": exc.message, "errors": {}}, status=exc.status_code)
        return Response({"authorization_url": url})


class GoogleLinkConfirmView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=GoogleAuthCallbackRequestSerializer,
        responses=MeSerializer,
        tags=["Autenticación"],
    )
    def post(self, request):
        serializer = GoogleAuthCallbackRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            state_data = consume_oauth_state(
                serializer.validated_data["state"],
                expected_purpose="link",
            )
            if state_data.get("user_id") != request.user.id:
                raise GoogleAuthError(
                    "La solicitud de vinculación no corresponde a tu sesión actual.",
                    status_code=403,
                    reason="link_user_mismatch",
                )
            identity = exchange_code_for_identity(
                code=serializer.validated_data["code"],
                redirect_uri=state_data["redirect_uri"],
                code_verifier=state_data["code_verifier"],
                expected_nonce=state_data["nonce"],
            )
        except GoogleAuthError as exc:
            registrar_evento_seguridad(
                request,
                evento="GOOGLE_LINK_FAIL",
                usuario=request.user,
                exito=False,
                detalle={"motivo": exc.reason},
            )
            return Response({"detail": exc.message, "errors": {}}, status=exc.status_code)

        if User.objects.filter(google_sub=identity.sub).exclude(pk=request.user.pk).exists():
            registrar_evento_seguridad(
                request,
                evento="GOOGLE_LINK_FAIL",
                usuario=request.user,
                exito=False,
                detalle={"motivo": "google_sub_en_uso", "google_email": identity.email},
            )
            return Response(
                {
                    "detail": "Esta cuenta de Google ya está vinculada a otro usuario de Cible.",
                    "errors": {},
                },
                status=status.HTTP_409_CONFLICT,
            )

        request.user.google_sub = identity.sub
        request.user.google_email = identity.email
        request.user.google_vinculado_en = timezone.now()
        request.user.save(update_fields=["google_sub", "google_email", "google_vinculado_en"])
        registrar_evento_seguridad(
            request,
            evento="GOOGLE_LINKED",
            usuario=request.user,
            detalle={"google_email": identity.email},
        )
        return Response(MeSerializer(request.user, context={"request": request}).data)


class GoogleUnlinkView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=MeSerializer, tags=["Autenticación"])
    def post(self, request):
        user = request.user
        if not user.google_sub:
            return Response(
                {"detail": "Tu cuenta no tiene una cuenta de Google vinculada.", "errors": {}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not user.has_usable_password():
            return Response(
                {
                    "detail": "Debes tener una contraseña activa antes de desvincular tu cuenta de Google.",
                    "errors": {},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        prev_email = user.google_email
        user.google_sub = None
        user.google_email = ""
        user.google_vinculado_en = None
        user.save(update_fields=["google_sub", "google_email", "google_vinculado_en"])
        registrar_evento_seguridad(
            request,
            evento="GOOGLE_UNLINKED",
            usuario=user,
            detalle={"google_email": prev_email},
        )
        return Response(MeSerializer(user, context={"request": request}).data)


class RefreshTokenView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        request=RefreshRequestSerializer,
        responses={200: {"type": "object", "properties": {"access": {"type": "string"}, "refresh": {"type": "string"}}}},
        tags=["Autenticación"],
    )
    def post(self, request):
        serializer = RefreshRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            old_refresh = RefreshToken(serializer.validated_data["refresh"])
            user = (
                User.objects.select_related("organizacion")
                .filter(id=old_refresh["user_id"], is_active=True)
                .first()
            )
            if not user:
                return Response({"detail": "Sesión inválida."}, status=status.HTTP_401_UNAUTHORIZED)
            if user.organizacion_id and not user.organizacion.activo:
                registrar_evento_seguridad(
                    request,
                    evento="REFRESH_ORG_SUSPENDED",
                    usuario=user,
                    organizacion=user.organizacion,
                    exito=False,
                )
                return Response(
                    {
                        "detail": (
                            "Tu organización se encuentra suspendida. "
                            "Contacta al administrador de la plataforma."
                        )
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
            if old_refresh.get("org_id") != user.organizacion_id:
                return Response({"detail": "Sesión inválida."}, status=status.HTTP_401_UNAUTHORIZED)
            old_refresh.blacklist()
            new_refresh = emitir_refresh_token(user)
            return Response(
                {"access": str(new_refresh.access_token), "refresh": str(new_refresh)}
            )
        except Exception:
            return Response(
                {"detail": "Tu sesión expiró. Inicia sesión nuevamente."},
                status=status.HTTP_401_UNAUTHORIZED,
            )


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=LogoutRequestSerializer, responses={200: None}, tags=["Autenticación"])
    def post(self, request):
        refresh_str = request.data.get("refresh")
        if refresh_str:
            try:
                RefreshToken(refresh_str).blacklist()
            except Exception:
                pass
        registrar_evento_seguridad(request, evento="LOGOUT", usuario=request.user)
        return Response({"detail": "Sesión cerrada correctamente."})


class LogoutAllSessionsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={200: None}, tags=["Autenticación"])
    def post(self, request):
        revoked = _revoke_all_user_tokens(request.user)
        registrar_evento_seguridad(
            request,
            evento="LOGOUT_ALL_SESSIONS",
            usuario=request.user,
            detalle={"tokens_revocados": revoked},
        )
        return Response({"detail": f"Se cerraron todas las sesiones activas ({revoked})."})


class MeView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(responses=MeSerializer, tags=["Autenticación"])
    def get(self, request):
        return Response(MeSerializer(request.user, context={"request": request}).data)

    @extend_schema(request=MeSerializer, responses=MeSerializer, tags=["Autenticación"])
    def patch(self, request):
        allowed_fields = {"nombre_completo", "telefono", "firma_chat", "en_servicio", "avatar"}
        payload = {k: v for k, v in request.data.items() if k in allowed_fields}
        serializer = MeSerializer(
            request.user, data=payload, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=ChangePasswordSerializer, responses={200: None}, tags=["Autenticación"])
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(serializer.validated_data["password_actual"]):
            registrar_evento_seguridad(
                request, evento="PASSWORD_CHANGE_FAIL", usuario=user, exito=False
            )
            return Response(
                {"detail": "La contraseña actual no coincide.", "errors": {"password_actual": ["Contraseña incorrecta."]}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.set_password(serializer.validated_data["password_nuevo"])
        user.ultimo_cambio_password = timezone.now()
        user.debe_cambiar_password = False
        user.save(update_fields=["password", "ultimo_cambio_password", "debe_cambiar_password"])
        _revoke_all_user_tokens(user)
        registrar_evento_seguridad(request, evento="PASSWORD_CHANGED", usuario=user)
        return Response({"detail": "Contraseña actualizada. Por seguridad se cerraron las demás sesiones."})


class TwoFASetupView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=TwoFASetupResponseSerializer, tags=["Seguridad 2FA"])
    def post(self, request):
        user = request.user
        TOTPDevice.objects.filter(user=user, confirmed=False).delete()
        issuer = user.organizacion.nombre_corto if user.organizacion_id else "CRM"
        device = TOTPDevice.objects.create(user=user, name="Authenticator", confirmed=False)
        otpauth_url = device.config_url
        if "issuer=" not in otpauth_url:
            otpauth_url += f"&issuer={issuer}"

        img = qrcode.make(otpauth_url)
        buf = BytesIO()
        img.save(buf, format="PNG")
        qr_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        secret_b32 = base64.b32encode(device.bin_key).decode("ascii").rstrip("=")
        return Response(
            {
                "secret": secret_b32,
                "otpauth_url": otpauth_url,
                "qr_data_url": f"data:image/png;base64,{qr_b64}",
            }
        )


class TwoFAConfirmView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=TwoFACodeSerializer, responses={200: None}, tags=["Seguridad 2FA"])
    def post(self, request):
        serializer = TwoFACodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        device = TOTPDevice.objects.filter(user=request.user, confirmed=False).last()
        if not device:
            return Response(
                {"detail": "No hay una configuración 2FA pendiente."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not device.verify_token(serializer.validated_data["code"]):
            return Response(
                {"detail": "Código 2FA incorrecto. Verifica la hora de tu teléfono."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        TOTPDevice.objects.filter(user=request.user, confirmed=True).delete()
        device.confirmed = True
        device.save(update_fields=["confirmed"])
        request.user.requiere_2fa = True
        request.user.save(update_fields=["requiere_2fa"])
        registrar_evento_seguridad(request, evento="2FA_ENABLED", usuario=request.user)
        return Response({"detail": "Doble verificación (2FA) activada correctamente."})


class TwoFADisableView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=TwoFACodeSerializer, responses={200: None}, tags=["Seguridad 2FA"])
    def post(self, request):
        if request.user.es_admin_plataforma:
            return Response(
                {"detail": "El administrador de plataforma no puede desactivar el 2FA.", "errors": {}},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = TwoFACodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        device = TOTPDevice.objects.filter(user=request.user, confirmed=True).first()
        if not device or not device.verify_token(serializer.validated_data["code"]):
            return Response(
                {"detail": "Código 2FA inválido."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        TOTPDevice.objects.filter(user=request.user).delete()
        request.user.requiere_2fa = False
        request.user.save(update_fields=["requiere_2fa"])
        registrar_evento_seguridad(request, evento="2FA_DISABLED", usuario=request.user)
        return Response({"detail": "Doble verificación (2FA) desactivada."})


class PermissionCatalogView(APIView):
    permission_classes = [IsAuthenticated, require_permission("core:rol:ver")]

    @extend_schema(responses=PermissionCodeSerializer(many=True), tags=["Roles y Permisos"])
    def get(self, request):
        qs = PermissionCode.objects.all()
        if not request.user.es_admin_plataforma:
            qs = [p for p in qs if not is_platform_only_permission(p.codigo)]
        return Response(PermissionCodeSerializer(qs, many=True).data)


class RoleViewSet(OrgScopedModelViewSet):
    org_model = Role
    serializer_class = RoleSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "core:rol:ver",
        "retrieve": "core:rol:ver",
        "create": "core:rol:crear",
        "update": "core:rol:editar",
        "partial_update": "core:rol:editar",
        "destroy": "core:rol:eliminar",
    }

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .prefetch_related("permisos")
            .annotate(usuarios_count=Count("usuarios"))
        )

    def perform_create(self, serializer):
        role = serializer.save(organizacion=self.get_organizacion())
        registrar_evento_seguridad(
            self.request, evento="ROLE_CREATED", detalle={"rol_id": role.id, "nombre": role.nombre}
        )

    def perform_update(self, serializer):
        role = serializer.save()
        registrar_evento_seguridad(
            self.request, evento="ROLE_UPDATED", detalle={"rol_id": role.id, "nombre": role.nombre}
        )

    def destroy(self, request, *args, **kwargs):
        role = self.get_object()
        if role.es_sistema:
            return Response(
                {"detail": "No se puede eliminar un rol base del sistema."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if role.usuarios.exists():
            return Response(
                {"detail": "Reasigna los usuarios de este rol antes de eliminarlo."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        role_id, nombre = role.id, role.nombre
        response = super().destroy(request, *args, **kwargs)
        registrar_evento_seguridad(
            request, evento="ROLE_DELETED", detalle={"rol_id": role_id, "nombre": nombre}
        )
        return response


class DepartmentViewSet(OrgScopedModelViewSet):
    org_model = Department
    serializer_class = DepartmentSerializer
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "core:departamento:ver",
        "retrieve": "core:departamento:ver",
        "create": "core:departamento:crear",
        "update": "core:departamento:editar",
        "partial_update": "core:departamento:editar",
        "destroy": "core:departamento:eliminar",
    }

    def get_queryset(self):
        qs = super().get_queryset().annotate(usuarios_count=Count("usuarios"))
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(Q(nombre__icontains=search) | Q(descripcion__icontains=search))
        return qs


class UserViewSet(OrgScopedModelViewSet):
    org_model = User
    serializer_class = UserSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    permission_classes = [IsAuthenticated, HasPermissionCode]
    permission_code_map = {
        "list": "core:usuario:ver",
        "retrieve": "core:usuario:ver",
        "create": "core:usuario:crear",
        "update": "core:usuario:editar",
        "partial_update": "core:usuario:editar",
        "destroy": "core:usuario:eliminar",
        "desbloquear": "core:usuario:editar",
    }

    def get_queryset(self):
        qs = (
            super()
            .get_queryset()
            .select_related("rol", "organizacion")
            .prefetch_related("departamentos")
        )
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(Q(nombre_completo__icontains=search) | Q(email__icontains=search))
        rol_id = self.request.query_params.get("rol")
        if rol_id:
            qs = qs.filter(rol_id=rol_id)
        activo = self.request.query_params.get("is_active")
        if activo in ("true", "false"):
            qs = qs.filter(is_active=(activo == "true"))
        return qs

    def perform_create(self, serializer):
        user = serializer.save(organizacion=self.get_organizacion())
        registrar_evento_seguridad(
            self.request,
            evento="USER_CREATED",
            detalle={"target_user_id": user.id, "email": user.email},
        )

    def perform_update(self, serializer):
        target = self.get_object()
        if target.id == self.request.user.id and serializer.validated_data.get("is_active") is False:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"is_active": ["No puedes desactivar tu propia cuenta."]})
        old_rol_id = target.rol_id
        user = serializer.save()
        if not user.is_active:
            _revoke_all_user_tokens(user)
        registrar_evento_seguridad(
            self.request,
            evento="USER_UPDATED",
            detalle={
                "target_user_id": user.id,
                "email": user.email,
                "rol_cambiado": old_rol_id != user.rol_id,
            },
        )

    def destroy(self, request, *args, **kwargs):
        target = self.get_object()
        if target.id == request.user.id:
            return Response(
                {"detail": "No puedes desactivar tu propia cuenta."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        target.is_active = False
        target.save(update_fields=["is_active"])
        _revoke_all_user_tokens(target)
        registrar_evento_seguridad(
            request,
            evento="USER_DEACTIVATED",
            detalle={"target_user_id": target.id, "email": target.email},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={200: None}, tags=["Usuarios"])
    @action(detail=True, methods=["post"])
    def desbloquear(self, request, pk=None):
        target = self.get_object()
        target.intentos_fallidos_login = 0
        target.bloqueado_hasta = None
        target.save(update_fields=["intentos_fallidos_login", "bloqueado_hasta"])
        registrar_evento_seguridad(
            request,
            evento="USER_UNLOCKED",
            detalle={"target_user_id": target.id, "email": target.email},
        )
        return Response({"detail": "Usuario desbloqueado correctamente."})


class SecurityAuditLogViewSet(OrgScopedReadOnlyModelViewSet):
    org_model = SecurityAuditLog
    serializer_class = SecurityAuditLogSerializer
    permission_classes = [IsAuthenticated, require_permission("core:auditoria:ver")]

    def get_queryset(self):
        qs = super().get_queryset().select_related("usuario")
        evento = self.request.query_params.get("evento", "").strip()
        if evento:
            qs = qs.filter(evento=evento)
        search = self.request.query_params.get("search", "").strip()
        if search:
            qs = qs.filter(Q(email_referencia__icontains=search) | Q(ip__icontains=search))
        return qs
