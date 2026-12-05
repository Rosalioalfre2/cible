from apps.core.models import Organization, SecurityAuditLog, User


def obtener_ip_cliente(request) -> str | None:
    if not request:
        return None
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def registrar_evento_seguridad(
    request,
    *,
    evento: str,
    usuario: User | None = None,
    organizacion: Organization | None = None,
    email_referencia: str = "",
    exito: bool = True,
    detalle: dict | None = None,
) -> SecurityAuditLog:
    user = usuario or (
        request.user if request and getattr(request, "user", None) and request.user.is_authenticated else None
    )
    org = organizacion or (user.organizacion if user and user.organizacion_id else None)
    ua = (request.META.get("HTTP_USER_AGENT", "")[:300]) if request else ""
    return SecurityAuditLog.objects.create(
        organizacion=org,
        usuario=user,
        email_referencia=email_referencia or (user.email if user else ""),
        evento=evento,
        ip=obtener_ip_cliente(request),
        user_agent=ua,
        exito=exito,
        detalle=detalle or {},
    )
