"""Helper de caché aislado por organización sobre `DatabaseCache` (PostgreSQL).

Toda clave de negocio en caché debe pasar por `org_cache_key` o `OrgCache` para
garantizar que dos organizaciones nunca compartan ni colisionen entradas.
"""

from django.core.cache import cache

from apps.core.tenancy import get_current_org_id


def _resolve_org_id(org_or_id=None) -> int:
    if org_or_id is None:
        org_id = get_current_org_id()
    elif isinstance(org_or_id, int):
        org_id = org_or_id
    else:
        org_id = getattr(org_or_id, "pk", None) or getattr(org_or_id, "id", None)
    if not org_id:
        raise ValueError("Se requiere una organización activa para acceder a la caché aislada.")
    return int(org_id)


def org_cache_key(org_or_id, key: str) -> str:
    """Construye una clave prefijada `org:<id>:<clave>`."""
    org_id = _resolve_org_id(org_or_id)
    clean_key = str(key).lstrip(":")
    return f"org:{org_id}:{clean_key}"


class OrgCache:
    """Envoltorio de `django.core.cache.cache` con prefijo obligatorio por organización."""

    def __init__(self, org_or_id=None, backend=None):
        self._org_or_id = org_or_id
        self._backend = backend if backend is not None else cache

    def make_key(self, key: str) -> str:
        return org_cache_key(self._org_or_id, key)

    def get(self, key: str, default=None):
        return self._backend.get(self.make_key(key), default)

    def set(self, key: str, value, timeout=None):
        return self._backend.set(self.make_key(key), value, timeout=timeout)

    def delete(self, key: str):
        return self._backend.delete(self.make_key(key))

    def get_or_set(self, key: str, default, timeout=None):
        return self._backend.get_or_set(self.make_key(key), default, timeout=timeout)

    def add(self, key: str, value, timeout=None):
        return self._backend.add(self.make_key(key), value, timeout=timeout)
