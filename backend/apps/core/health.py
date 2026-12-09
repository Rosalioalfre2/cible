"""Chequeos de salud baratos para `/api/core/health/`: sin llamadas externas y sin exponer secretos."""

from datetime import timedelta

from django.db import connection
from django.utils import timezone

# Un worker vivo late cada ~10 s; sin latido en este margen se considera caído.
LATIDO_MAXIMO = timedelta(seconds=60)
# Un trabajo pendiente y ya programado que lleva más que esto sin tomarse está atascado.
TRABAJO_ATASCADO_DESDE = timedelta(minutes=5)


def clasificar_worker(ultimo_latido, atascados: int, ahora=None) -> str:
    """`ok` | `inactivo` (sin worker pero sin cola pendiente) | `error` (cola atascada sin worker vivo)."""
    ahora = ahora or timezone.now()
    if ultimo_latido is not None and ahora - ultimo_latido <= LATIDO_MAXIMO:
        return "ok"
    return "error" if atascados else "inactivo"


def estado_worker() -> dict:
    """Latido del worker de procrastinate y trabajos atascados (solo PostgreSQL)."""
    if connection.vendor != "postgresql":
        return {"estado": "no_disponible", "ultimo_latido": None, "trabajos_atascados": 0}
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT max(last_heartbeat) FROM procrastinate_workers")
            latido = cur.fetchone()[0]
            cur.execute(
                "SELECT count(*) FROM procrastinate_jobs WHERE status = 'todo' "
                "AND coalesce(scheduled_at, now()) < now() - %s",
                [TRABAJO_ATASCADO_DESDE],
            )
            atascados = cur.fetchone()[0]
    except Exception:
        return {"estado": "error", "ultimo_latido": None, "trabajos_atascados": 0}
    return {
        "estado": clasificar_worker(latido, atascados),
        "ultimo_latido": latido,
        "trabajos_atascados": atascados,
    }


def estado_ia() -> dict:
    """Resumen agregado de proveedores de IA (todas las organizaciones, sin nombres ni claves)."""
    from apps.ai_engine.models import AIProviderConfig

    try:
        activos = AIProviderConfig.objects.unscoped().filter(activo=True)
        total = activos.count()
        mock = activos.filter(api_key_cifrada="").count()
    except Exception:
        return {"estado": "error", "activos": 0, "modo_mock": 0}
    estado = "sin_configurar" if total == 0 else "mock" if mock == total else "ok"
    return {"estado": estado, "activos": total, "modo_mock": mock}
