import pytest


@pytest.fixture(autouse=True)
def _envios_en_captura(settings):
    """Las pruebas nunca deben enviar nada real, aunque el .env local tenga OUTBOUND_MODE=live."""
    settings.OUTBOUND_MODE = "captura"
