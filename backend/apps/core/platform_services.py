"""Servicios de administración de plataforma: alta de organizaciones, métricas y acceso de soporte."""

import secrets
from datetime import datetime, timedelta

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.tokens import AccessToken

from apps.ai_engine.models import AIProviderConfig
from apps.ai_engine.services import estado_consumo
from apps.channels.models import Channel
from apps.core.models import Organization, OrganizationDomain, User
from apps.core.org_bootstrap import sembrar_areas, sembrar_permisos, sembrar_roles
from apps.crm.bootstrap import sembrar_tablero_base
from apps.inbox.models import Conversation

CAMPOS_ORGANIZACION = (
    "nombre", "nombre_corto", "slug", "eslogan", "descripcion", "zona_horaria", "idioma",
    "sitio_web", "correo_contacto", "telefono_contacto", "direccion",
)


def generar_password_temporal() -> str:
    return secrets.token_urlsafe(12)


@transaction.atomic
def crear_organizacion(
    *, admin_email: str, admin_nombre: str, dominio: str = "", password: str = "", **datos
) -> tuple[Organization, User, str]:
    """Crea organización, roles, área, tablero, dominio y primer administrador en una transacción.

    Devuelve (organización, administrador, contraseña temporal en claro).
    """
    admin_email = admin_email.lower().strip()
    if User.objects.filter(email__iexact=admin_email).exists():
        raise ValueError("Ya existe un usuario con ese correo (el correo es único en toda la plataforma).")
    password = password or generar_password_temporal()
    validate_password(password)

    sembrar_permisos()
    org = Organization.objects.create(
        **{k: v for k, v in datos.items() if k in CAMPOS_ORGANIZACION and v not in (None, "")}
    )
    if dominio:
        OrganizationDomain.objects.create(organizacion=org, dominio=dominio, es_principal=True)
    roles = sembrar_roles(org)
    sembrar_areas(org)
    sembrar_tablero_base(org)
    admin = User.objects.create_user(
        email=admin_email,
        password=password,
        username=admin_email,
        nombre_completo=admin_nombre,
        organizacion=org,
        rol=roles["Administrador"],
        is_superuser=True,
        is_staff=False,
        debe_cambiar_password=True,
    )
    admin.departamentos.set(org.departamentos.all())
    return org, admin, password


def metricas_organizacion(org: Organization) -> dict:
    inicio_mes = timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    usuarios = User.objects.filter(organizacion=org)
    canales = Channel.objects.for_org(org)
    return {
        "organizacion_id": org.id,
        "usuarios": {"total": usuarios.count(), "activos": usuarios.filter(is_active=True).count()},
        "canales": {"total": canales.count(), "activos": canales.filter(activo=True).count()},
        "conversaciones_mes": Conversation.objects.for_org(org).filter(creado_en__gte=inicio_mes).count(),
        "consumo_ia": [
            estado_consumo(p) for p in AIProviderConfig.objects.for_org(org).filter(activo=True)
        ],
    }


def primer_administrador(org: Organization, usuario_id: int | None = None) -> User | None:
    qs = User.objects.filter(organizacion=org, is_active=True)
    if usuario_id:
        return qs.filter(pk=usuario_id).first()
    return (
        qs.filter(rol__nombre="Administrador").order_by("id").first()
        or qs.filter(is_superuser=True).order_by("id").first()
    )


def emitir_token_soporte(admin_plataforma: User, destino: User) -> tuple[str, datetime]:
    """Access token de vida corta, sin refresh, con `org_id` forzado a la organización destino."""
    minutos = getattr(settings, "PLATAFORMA_ENTRAR_COMO_MINUTOS", 15)
    token = AccessToken.for_user(destino)
    token["org_id"] = destino.organizacion_id
    token["soporte_por"] = admin_plataforma.id
    token.set_exp(lifetime=timedelta(minutes=minutos))
    return str(token), timezone.now() + timedelta(minutes=minutos)
