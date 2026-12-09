import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.channels.models import Channel
from apps.contacts.duplicados import clave_telefono
from apps.contacts.models import Contact, ContactTag
from apps.core.models import Organization, Role, User
from apps.inbox.models import Conversation, Message


@pytest.fixture
def env(db):
    call_command("seed_permisos")
    org = Organization.objects.first()
    mk = lambda email, rol: User.objects.create_user(  # noqa: E731
        email=email, password="Pass2026!!x", nombre_completo=email, organizacion=org,
        rol=Role.objects.get(organizacion=org, nombre=rol))
    c, c2 = APIClient(), APIClient()
    c.force_authenticate(mk("a@dup.org", "Administrador"))
    c2.force_authenticate(mk("b@dup.org", "Asesor de Atención"))
    return {"org": org, "c": c, "asesor": c2}


def test_clave_telefono():
    assert clave_telefono("+1 (555) 123-4567") == clave_telefono("5551234567") == "5551234567"
    assert clave_telefono("123") == ""


def test_detectar_y_fusionar(env):
    org = env["org"]
    tag_a, tag_b = (ContactTag.objects.create(organizacion=org, nombre=n) for n in ("A", "B"))
    p = Contact.objects.create(organizacion=org, nombre="Ana", telefono="+503 7000 0000", correo="ana@x.org")
    d = Contact.objects.create(organizacion=org, nombre="Ana", whatsapp_id="50370000000", ciudad="SS",
                               habeas_data_estado="opt_out", notas="vip")
    otro = Contact.objects.create(organizacion=org, nombre="Luis", telefono="+503 6111 2222")
    p.etiquetas.add(tag_a)
    d.etiquetas.add(tag_b)
    ch = Channel.objects.create(organizacion=org, nombre="WA", tipo=Channel.TipoCanal.WHATSAPP_QR)
    conv = Conversation.objects.create(organizacion=org, canal=ch, contacto_external_id="50370000000",
                                       contacto_id_ref=d.id)
    Message.objects.create(organizacion=org, conversacion=conv, direccion="entrante", contenido="hola")

    r = env["c"].get("/api/contacts/contactos/duplicados/")
    assert r.status_code == 200, r.data
    assert len(r.data) == 1 and {x["id"] for x in r.data[0]["contactos"]} == {p.id, d.id}
    assert otro.id not in {x["id"] for x in r.data[0]["contactos"]}

    r = env["c"].post("/api/contacts/contactos/fusionar/", {"principal": p.id, "duplicados": [d.id]},
                      format="json")
    assert r.status_code == 200, r.data
    p.refresh_from_db(), d.refresh_from_db(), conv.refresh_from_db()
    assert not d.activo and conv.contacto_id_ref == p.id
    assert set(p.etiquetas.values_list("nombre", flat=True)) == {"A", "B"}
    assert p.ciudad == "SS" and p.whatsapp_id == "50370000000" and "vip" in p.notas
    assert p.habeas_data_estado == "opt_out"  # la baja prevalece
    assert p.historial_habeas_data.filter(canal="fusion").exists()
    assert env["c"].get("/api/contacts/contactos/duplicados/").data == []

    t = env["c"].get(f"/api/contacts/contactos/{p.id}/linea-tiempo/")
    assert t.status_code == 200 and t.data[0]["contenido"] == "hola" and t.data[0]["canal"] == "WA"


def test_fusionar_requiere_permiso_y_valida(env):
    org = env["org"]
    p = Contact.objects.create(organizacion=org, nombre="A", correo="a@x.org")
    assert env["asesor"].get("/api/contacts/contactos/duplicados/").status_code == 403
    r = env["c"].post("/api/contacts/contactos/fusionar/", {"principal": p.id, "duplicados": [p.id]},
                      format="json")
    assert r.status_code == 400
