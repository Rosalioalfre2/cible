import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.campaigns.models import CsatResponse
from apps.channels.models import Channel
from apps.contacts.models import Contact
from apps.crm.models import Case
from apps.inbox.models import Conversation


def _conteos():
    return (Contact.objects.count(), Conversation.objects.count(), Case.objects.count(),
            CsatResponse.objects.count(), Channel.objects.count())


@pytest.mark.django_db
def test_seed_demo_idempotente_y_reset():
    for cmd in ("seed_permisos", "seed_crm_base", "seed_admin", "seed_demo"):
        call_command(cmd)
    primero = _conteos()
    assert Contact.objects.filter(correo__endswith="@example.org").count() == 40
    assert Conversation.objects.count() == 25
    assert Contact.objects.filter(habeas_data_estado="opt_out").exists()
    assert Channel.objects.filter(nombre__startswith="Demo ", estado="desconectado").count() == 3
    call_command("seed_demo")
    assert _conteos() == primero
    call_command("seed_demo", "--reset")
    assert Contact.objects.count() == Conversation.objects.count() == Case.objects.count() == 0


@pytest.mark.django_db
def test_seed_demo_se_niega_en_produccion(settings):
    settings.APP_ENV = "production"
    with pytest.raises(CommandError):
        call_command("seed_demo")
