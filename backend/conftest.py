import pytest


@pytest.fixture(autouse=True)
def _envios_en_captura(settings):
    """Las pruebas nunca deben enviar nada real, aunque el .env local tenga OUTBOUND_MODE=live."""
    settings.OUTBOUND_MODE = "captura"


@pytest.fixture(autouse=True)
def _cache_limpia():
    """Los contadores de throttle viven en DatabaseCache: sin vaciarla, un test agota el cupo de los siguientes."""
    from django.core.cache import cache

    try:
        cache.clear()
    except Exception:  # sin acceso a BD (pruebas sin django_db)
        pass
