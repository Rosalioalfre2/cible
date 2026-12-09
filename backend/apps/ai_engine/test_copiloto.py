import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.channels.models import Channel
from apps.contacts.models import Contact
from apps.core.models import Organization, Role, User
from apps.inbox.models import Conversation, Message

from . import services
from .models import AIProviderConfig, AITaskRoute, ConversationSummary, KnowledgeDocument


@pytest.fixture
def env(db):
    call_command("seed_permisos")
    org = Organization.objects.first()
    u = User.objects.create_user(email="a@cop.org", password="Pass2026!!x", nombre_completo="A",
                                 organizacion=org, rol=Role.objects.get(organizacion=org, nombre="Administrador"))
    c = APIClient()
    c.force_authenticate(u)
    prov = AIProviderConfig.objects.create(organizacion=org, nombre="P", tipo="openai", modelos=["m"])
    for f in ("copiloto", "resumen", "embeddings"):
        AITaskRoute.objects.create(organizacion=org, funcion=f, proveedor=prov, modelo="m")
    ch = Channel.objects.create(organizacion=org, nombre="WA", tipo=Channel.TipoCanal.WHATSAPP_QR)
    ct = Contact.objects.create(organizacion=org, nombre="Ana")
    conv = Conversation.objects.create(organizacion=org, canal=ch, contacto_external_id="1",
                                       contacto_id_ref=ct.id)
    Message.objects.create(organizacion=org, conversacion=conv, direccion="entrante", contenido="¿Horarios?")
    return {"org": org, "c": c, "conv": conv, "ct": ct, "user": u}


def test_sugerencias_con_rag(env):
    doc = KnowledgeDocument.objects.create(organizacion=env["org"], titulo="FAQ", contenido="Abrimos de 8 a 5.")
    services.indexar_documento(doc)
    r = env["c"].post(f"/api/ia/conversaciones/{env['conv'].id}/sugerencias/")
    assert r.status_code == 200, r.data
    assert r.data["usa_conocimiento"] is True and r.data["mock"] is True and r.data["sugerencias"]


def test_sugerencias_sin_ruta_422_y_sin_rag_ok(env):
    r = env["c"].post(f"/api/ia/conversaciones/{env['conv'].id}/sugerencias/")
    assert r.status_code == 200 and r.data["usa_conocimiento"] is False
    AITaskRoute.objects.filter(funcion="copiloto").delete()
    assert env["c"].post(f"/api/ia/conversaciones/{env['conv'].id}/sugerencias/").status_code == 422


def test_sugerencias_respeta_tope(env):
    AIProviderConfig.objects.update(tope_diario_usd="0.01")
    from .models import AIUsageLog
    AIUsageLog.objects.create(organizacion=env["org"], funcion="x", proveedor=AIProviderConfig.objects.first(),
                              costo_usd="0.02")
    assert env["c"].post(f"/api/ia/conversaciones/{env['conv'].id}/sugerencias/").status_code == 422


def test_resumen_guardado_en_contacto(env):
    r = env["c"].post(f"/api/ia/conversaciones/{env['conv'].id}/resumen/")
    assert r.status_code == 201, r.data
    assert ConversationSummary.objects.get().contacto_id == env["ct"].id
    d = env["c"].get(f"/api/contacts/contactos/{env['ct'].id}/360/")
    assert d.data["resumenes_ia"][0]["texto"]


def test_consumo_por_funcion(env):
    env["c"].post(f"/api/ia/conversaciones/{env['conv'].id}/resumen/")
    r = env["c"].get("/api/ia/consumo/")
    assert r.data["por_funcion"][0]["funcion"] == "resumen"
