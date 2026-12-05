"""Cliente de plantillas Meta (Graph API) con modo captura (sin red)."""
import httpx
from django.conf import settings

from apps.channels.adapters import DEFAULT_META_GRAPH_URL, DEFAULT_META_GRAPH_VERSION
from apps.channels.models import Channel


def listar_plantillas_meta(channel: Channel, http_client: httpx.Client | None = None) -> list[dict]:
    """Lista plantillas del WABA. En captura devuelve `configuracion['plantillas_simuladas']`."""
    if settings.OUTBOUND_MODE != "live" and http_client is None:
        return list((channel.configuracion or {}).get("plantillas_simuladas", []))
    cfg = channel.configuracion or {}
    base = (channel.api_base_url or DEFAULT_META_GRAPH_URL).rstrip("/")
    version = cfg.get("graph_api_version") or DEFAULT_META_GRAPH_VERSION
    url = f"{base}/{version}/{channel.waba_id}/message_templates"
    headers = {"Authorization": f"Bearer {channel.access_token}"}
    client = http_client or httpx.Client(timeout=30)
    resultado: list[dict] = []
    params: dict = {"limit": 100}
    while url:
        resp = client.get(url, headers=headers, params=params)
        resp.raise_for_status()
        data = resp.json()
        resultado += data.get("data", [])
        url = data.get("paging", {}).get("next")
        params = {}
    return resultado
