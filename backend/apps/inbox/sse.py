import asyncio
import json
import logging

import psycopg
from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import connection
from django.http import JsonResponse, StreamingHttpResponse
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

from apps.channels.observability import log_structured
from apps.core.models import User
from apps.inbox.realtime import format_sse_frame, get_pg_channel_name, subscribe_local

logger = logging.getLogger("apps.inbox.sse")


def _extract_jwt_token(request) -> str:
    auth_header = request.META.get("HTTP_AUTHORIZATION", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return (request.GET.get("token") or "").strip()


def _authenticate_sse_user(raw_token: str) -> tuple[User | None, bool, bool, set[int]]:
    """Valida JWT, estado activo de la organización y permisos para el stream SSE.

    Retorna `(user, org_suspended, can_view_all, department_ids)`.
    """
    if not raw_token:
        return None, False, False, set()
    jwt_auth = JWTAuthentication()
    try:
        validated = jwt_auth.get_validated_token(raw_token)
        user = jwt_auth.get_user(validated)
    except (InvalidToken, TokenError, Exception):
        return None, False, False, set()

    if not user or not user.is_active or not user.organizacion_id:
        return None, False, False, set()

    if not user.organizacion.activo:
        return user, True, False, set()

    if not user.has_perm_code("inbox:conversacion:ver"):
        return user, False, False, set()

    can_view_all = user.has_perm_code("inbox:conversacion:ver_todas")
    dept_ids = set(user.departamentos.values_list("id", flat=True))
    return user, False, can_view_all, dept_ids


def _event_visible_to_user(
    envelope: dict,
    *,
    organizacion_id: int | None = None,
    user_id: int,
    can_view_all: bool,
    dept_ids: set[int],
) -> bool:
    """Filtra eventos SSE por organización (defensa en profundidad) y visibilidad del usuario."""
    if organizacion_id is not None and envelope.get("organizacion_id") != organizacion_id:
        return False
    if can_view_all:
        return True
    data = envelope.get("data") or {}
    mencionados = data.get("mencionados_ids") or []
    if user_id in mencionados:
        return True
    asignado_a_id = data.get("asignado_a_id")
    if asignado_a_id == user_id:
        return True
    if asignado_a_id is None:
        dep_id = data.get("departamento_id")
        if dep_id is None or dep_id in dept_ids:
            return True
    return False


def _build_pg_conninfo() -> str:
    db_url = getattr(settings, "DATABASE_URL", "").strip()
    if db_url:
        return db_url
    cfg = settings.DATABASES["default"]
    parts = [
        f"dbname={cfg['NAME']}",
        f"user={cfg['USER']}",
        f"password={cfg['PASSWORD']}",
        f"host={cfg.get('HOST') or 'localhost'}",
        f"port={cfg.get('PORT') or 5432}",
    ]
    return " ".join(parts)


async def _stream_postgres_events(
    *,
    organizacion_id: int,
    user_id: int,
    can_view_all: bool,
    dept_ids: set[int],
    heartbeat_seconds: float,
    max_events: int | None,
):
    pg_channel = get_pg_channel_name(organizacion_id)
    conninfo = _build_pg_conninfo()
    sent = 0

    yield format_sse_frame(
        "connected",
        {
            "organizacion_id": organizacion_id,
            "user_id": user_id,
            "backend": "postgresql_listen_notify",
            "channel": pg_channel,
        },
    )

    conn = await psycopg.AsyncConnection.connect(conninfo, autocommit=True)
    try:
        await conn.execute(f"LISTEN {pg_channel}")
        log_structured(
            logger,
            logging.INFO,
            "sse.pg_listening",
            organizacion_id=organizacion_id,
            user_id=user_id,
            pg_channel=pg_channel,
        )
        while True:
            got_event = False
            async for notify in conn.notifies(timeout=heartbeat_seconds):
                got_event = True
                try:
                    envelope = json.loads(notify.payload)
                except (TypeError, ValueError):
                    continue
                if not _event_visible_to_user(
                    envelope,
                    organizacion_id=organizacion_id,
                    user_id=user_id,
                    can_view_all=can_view_all,
                    dept_ids=dept_ids,
                ):
                    continue
                yield format_sse_frame(
                    envelope.get("event", "message"),
                    envelope,
                    event_id=envelope.get("id"),
                )
                sent += 1
                if max_events is not None and sent >= max_events:
                    return
            if not got_event:
                yield ": heartbeat\n\n"
    except asyncio.CancelledError:
        return
    finally:
        await conn.close()


async def _stream_local_events(
    *,
    organizacion_id: int,
    user_id: int,
    can_view_all: bool,
    dept_ids: set[int],
    heartbeat_seconds: float,
    max_events: int | None,
):
    queue, unsubscribe = subscribe_local(organizacion_id)
    sent = 0
    try:
        yield format_sse_frame(
            "connected",
            {
                "organizacion_id": organizacion_id,
                "user_id": user_id,
                "backend": "in_memory_fallback",
                "channel": get_pg_channel_name(organizacion_id),
            },
        )
        while True:
            try:
                envelope = await asyncio.wait_for(queue.get(), timeout=heartbeat_seconds)
            except TimeoutError:
                yield ": heartbeat\n\n"
                continue
            if not _event_visible_to_user(
                envelope,
                organizacion_id=organizacion_id,
                user_id=user_id,
                can_view_all=can_view_all,
                dept_ids=dept_ids,
            ):
                continue
            yield format_sse_frame(
                envelope.get("event", "message"),
                envelope,
                event_id=envelope.get("id"),
            )
            sent += 1
            if max_events is not None and sent >= max_events:
                return
    except asyncio.CancelledError:
        return
    finally:
        unsubscribe()


async def inbox_sse_stream_view(request):
    """Endpoint ASGI Server-Sent Events (SSE) para actualizaciones en tiempo real del Inbox.

    Soporta `Authorization: Bearer <jwt>` o `?token=<jwt>` (compatibilidad con EventSource).
    Usa PostgreSQL `LISTEN/NOTIFY` en producción y un bus asyncio local cuando corre sobre SQLite.
    """
    if request.method != "GET":
        return JsonResponse({"detail": "Método no permitido."}, status=405)

    raw_token = _extract_jwt_token(request)
    user, org_suspended, can_view_all, dept_ids = await sync_to_async(_authenticate_sse_user)(
        raw_token
    )
    if user is None:
        return JsonResponse(
            {"detail": "Autenticación requerida para conectar al stream en tiempo real."},
            status=401,
        )
    if org_suspended:
        return JsonResponse(
            {"detail": "Tu organización se encuentra suspendida."},
            status=403,
        )
    has_perm = await sync_to_async(user.has_perm_code)("inbox:conversacion:ver")
    if not has_perm:
        return JsonResponse(
            {"detail": "No tienes permisos para acceder al stream de la bandeja."},
            status=403,
        )

    try:
        heartbeat = float(request.GET.get("heartbeat", "20"))
        heartbeat = max(1.0, min(heartbeat, 60.0))
    except ValueError:
        heartbeat = 20.0

    max_events: int | None = None
    raw_max = request.GET.get("max_events")
    if raw_max:
        try:
            max_events = max(1, int(raw_max))
        except ValueError:
            max_events = None

    use_postgres = connection.vendor == "postgresql"
    stream_fn = _stream_postgres_events if use_postgres else _stream_local_events
    generator = stream_fn(
        organizacion_id=user.organizacion_id,
        user_id=user.id,
        can_view_all=can_view_all,
        dept_ids=dept_ids,
        heartbeat_seconds=heartbeat,
        max_events=max_events,
    )

    response = StreamingHttpResponse(generator, content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response
