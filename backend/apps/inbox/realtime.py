import asyncio
import json
import logging
import re
import threading
import uuid
from collections import defaultdict

from django.db import connection, transaction
from django.utils import timezone

from apps.channels.observability import log_structured

logger = logging.getLogger("apps.inbox.realtime")

_CHANNEL_RE = re.compile(r"^inbox_org_\d+$")
_MAX_PG_NOTIFY_BYTES = 7500

# Bus local en memoria para entorno de pruebas / SQLite (y espejo en proceso único)
_lock = threading.Lock()
_local_subscribers: dict[int, set[tuple[asyncio.AbstractEventLoop | None, asyncio.Queue]]] = (
    defaultdict(set)
)


def get_pg_channel_name(organizacion_id: int) -> str:
    name = f"inbox_org_{int(organizacion_id)}"
    if not _CHANNEL_RE.match(name):
        raise ValueError("Nombre de canal PostgreSQL inválido.")
    return name


def subscribe_local(organizacion_id: int) -> tuple[asyncio.Queue, callable]:
    """Registra una cola asyncio para recibir eventos locales de la organización."""
    queue: asyncio.Queue = asyncio.Queue(maxsize=200)
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    entry = (loop, queue)
    with _lock:
        _local_subscribers[int(organizacion_id)].add(entry)

    def _unsubscribe():
        with _lock:
            _local_subscribers[int(organizacion_id)].discard(entry)
            if not _local_subscribers[int(organizacion_id)]:
                _local_subscribers.pop(int(organizacion_id), None)

    return queue, _unsubscribe


def _dispatch_local(organizacion_id: int, envelope: dict) -> None:
    with _lock:
        subs = list(_local_subscribers.get(int(organizacion_id), ()))
    for loop, queue in subs:
        if loop is not None and loop.is_running():
            def _put(q=queue, item=envelope):
                try:
                    q.put_nowait(item)
                except asyncio.QueueFull:
                    pass

            loop.call_soon_threadsafe(_put)
        else:
            try:
                queue.put_nowait(envelope)
            except asyncio.QueueFull:
                pass


def _emit_pg_notify(pg_channel: str, raw_json: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_notify(%s, %s)", [pg_channel, raw_json])


def publish_inbox_event(organizacion_id: int, event_type: str, data: dict) -> dict:
    """Publica un evento en tiempo real vía PostgreSQL LISTEN/NOTIFY (y bus local).

    Si se ejecuta dentro de un bloque `transaction.atomic()`, el `pg_notify` y el
    despacho local se ejecutan en `transaction.on_commit` para garantizar consistencia.
    """
    pg_channel = get_pg_channel_name(organizacion_id)
    envelope = {
        "id": uuid.uuid4().hex,
        "event": event_type,
        "organizacion_id": int(organizacion_id),
        "timestamp": timezone.now().isoformat(),
        "data": data,
    }
    raw_json = json.dumps(envelope, ensure_ascii=False, default=str)
    if len(raw_json.encode("utf-8")) > _MAX_PG_NOTIFY_BYTES:
        # Compactar si el payload excede el límite seguro de PostgreSQL NOTIFY (8 KB)
        compact_data = {
            k: v
            for k, v in data.items()
            if k
            in (
                "conversacion_id",
                "mensaje_id",
                "nota_id",
                "asignado_a_id",
                "departamento_id",
                "estado",
                "mencionados_ids",
            )
        }
        envelope["data"] = compact_data
        raw_json = json.dumps(envelope, ensure_ascii=False, default=str)

    def _deliver():
        backend_used = "local_memory"
        if connection.vendor == "postgresql":
            try:
                _emit_pg_notify(pg_channel, raw_json)
                backend_used = "postgresql_notify"
            except Exception as exc:
                log_structured(
                    logger,
                    logging.ERROR,
                    "realtime.pg_notify_failed",
                    organizacion_id=organizacion_id,
                    pg_channel=pg_channel,
                    error=str(exc),
                )
        _dispatch_local(organizacion_id, envelope)
        log_structured(
            logger,
            logging.INFO,
            "ingest.notify_published",
            organizacion_id=organizacion_id,
            event_type=event_type,
            pg_channel=pg_channel,
            backend=backend_used,
            conversacion_id=data.get("conversacion_id"),
            mensaje_id=data.get("mensaje_id"),
        )

    if connection.in_atomic_block:
        transaction.on_commit(_deliver)
    else:
        _deliver()

    return envelope


def format_sse_frame(event_name: str, data: dict, event_id: str | None = None) -> str:
    """Formatea un evento conforme al estándar Server-Sent Events (SSE)."""
    lines: list[str] = []
    if event_id:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event_name}")
    lines.append(f"data: {json.dumps(data, ensure_ascii=False, default=str)}")
    return "\n".join(lines) + "\n\n"
