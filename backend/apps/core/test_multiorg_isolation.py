"""Pruebas de aislamiento multi-organización (Fase 2).

Cubren:
- OrgScopedManager + contextvar + OrganizationContextMiddleware
- Bloqueo 403 para usuarios sin organización (incluyendo OrganizationConfigView._get_org)
- Aislamiento CRUD (leer, editar, borrar -> 404) entre Org A y Org B en todos los módulos
- Bloqueo de organizaciones suspendidas en login, refresh JWT, API, SSE, webhooks y tareas
- MetaWebhookView con webhook_token obligatorio + migración single-org + comando
- Protección contra secuestro de instancias Evolution compartidas + unicidad (tipo, external_id)
- Restricción de Django /admin/, BackupStatusView, PermissionCatalogView, RoleSerializer y seed_admin
- Cierre de fugas en flows (ProcesarEventoView, RealIO, validar_grafo), campaigns (SequenceStep),
  CRM (Case.conversacion_id), Inbox (Conversation.contacto_id_ref), EmailPushWebhookView,
  SSE, caché/throttles, RAG, media/adjuntos privados y tareas Procrastinate.
"""

import asyncio
import json
from datetime import timedelta
from io import StringIO

import pytest
from django.contrib import admin
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import RequestFactory
from django.utils import timezone
from rest_framework.test import APIClient

from apps.ai_engine import reports as ai_reports
from apps.ai_engine import services as ai_services
from apps.ai_engine.adapters import AIError
from apps.ai_engine.models import (
    AIPrompt,
    AIProviderConfig,
    AIReport,
    AITaskRoute,
    KnowledgeChunk,
    KnowledgeDocument,
)
from apps.campaigns import services as camp_services
from apps.campaigns.models import Campaign, Sequence, SequenceStep, Template, ZonaHorariaRegla
from apps.channels.email import ParsedEmailAttachment, _save_email_attachments
from apps.channels.evolution import EvolutionAPIClient, EvolutionAPIError
from apps.channels.meta import compute_meta_hmac_signature
from apps.channels.models import (
    Channel,
    EmailAccount,
    EmailTemplate,
    OutboundCapture,
    WebhookEventLog,
)
from apps.channels.tasks import (
    sincronizar_cuenta_correo_task,
    sincronizar_cuentas_correo_task,
)
from apps.channels.throttles import WebhookRateThrottle
from apps.contacts.models import (
    AlliedOrganization,
    Contact,
    ContactTag,
    CustomFieldDefinition,
    HabeasDataRequest,
)
from apps.contacts.services import etiquetar_contacto
from apps.core.authentication import emitir_refresh_token
from apps.core.cache import OrgCache
from apps.core.models import Department, Organization, PermissionCode, Role, SecurityAuditLog, User
from apps.core.tenancy import get_current_org_id, org_context
from apps.crm.models import ActivityType, Board, BoardStage, Case, CaseActivity, CaseNote
from apps.flows import engine as flow_engine
from apps.flows.models import Flow, FlowRun, FlowVersion
from apps.flows.tasks import ejecutar_run_task
from apps.inbox.models import ACDRule, Conversation, Message, QuickReply, SLAPolicy
from apps.inbox.realtime import publish_inbox_event, subscribe_local
from apps.inbox.services import derivar_conversacion, enviar_mensaje_flujo
from apps.inbox.sse import _event_visible_to_user, inbox_sse_stream_view
from apps.social import services as social_services
from apps.social.models import Comment, CommentRule, ScheduledPost

TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _client(user=None) -> APIClient:
    c = APIClient()
    if user is not None:
        c.force_authenticate(user=user)
    return c


def _jwt_client(user) -> APIClient:
    refresh = emitir_refresh_token(user)
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return c


def _crear_rol_admin(org: Organization) -> Role:
    role, _ = Role.objects.unscoped().get_or_create(
        organizacion=org,
        nombre="Administrador",
        defaults={"es_sistema": True},
    )
    perms = [
        p
        for p in PermissionCode.objects.all()
        if p.codigo != "core:respaldo:ver" and not p.codigo.startswith("plataforma:")
    ]
    role.permisos.set(perms)
    return role


@pytest.fixture
def two_orgs(db):
    call_command("seed_permisos")
    org_a = Organization.objects.first()
    org_b = Organization.objects.create(nombre="Organización B", slug="org-b", nombre_corto="OrgB")

    role_a = _crear_rol_admin(org_a)
    role_b = _crear_rol_admin(org_b)

    dep_a = Department.objects.unscoped().filter(organizacion=org_a).first()
    dep_b = Department.objects.create(organizacion=org_b, nombre="Atención Org B")

    admin_a = User.objects.create_user(
        email="admin.a@orga.org",
        password="Password2026!A",
        nombre_completo="Admin Org A",
        organizacion=org_a,
        rol=role_a,
    )
    admin_b = User.objects.create_user(
        email="admin.b@orgb.org",
        password="Password2026!B",
        nombre_completo="Admin Org B",
        organizacion=org_b,
        rol=role_b,
    )
    platform_admin = User.objects.create_superuser(
        email="plataforma@cible.org",
        password="Platform2026!X",
        nombre_completo="Admin Plataforma",
        organizacion=None,
    )
    return {
        "org_a": org_a,
        "org_b": org_b,
        "role_a": role_a,
        "role_b": role_b,
        "dep_a": dep_a,
        "dep_b": dep_b,
        "admin_a": admin_a,
        "admin_b": admin_b,
        "platform": platform_admin,
        "ca": _client(admin_a),
        "cb": _client(admin_b),
        "cp": _client(platform_admin),
    }


# ---------------------------------------------------------------------------
# 1. OrgScopedManager + contextvar + middleware + 403 sin organización
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_org_scoped_manager_and_contextvar_isolation(two_orgs):
    org_a, org_b = two_orgs["org_a"], two_orgs["org_b"]
    c_a = Contact.objects.create(organizacion=org_a, nombre="Ana", apellido="A")
    c_b = Contact.objects.create(organizacion=org_b, nombre="Beto", apellido="B")

    board_a = Board.objects.create(organizacion=org_a, nombre="Tablero A")
    board_b = Board.objects.create(organizacion=org_b, nombre="Tablero B")
    stage_a = BoardStage.objects.create(tablero=board_a, nombre="Etapa A")
    stage_b = BoardStage.objects.create(tablero=board_b, nombre="Etapa B")

    assert get_current_org_id() is None
    assert Contact.objects.count() >= 2

    with org_context(org_a):
        assert get_current_org_id() == org_a.id
        assert list(Contact.objects.values_list("id", flat=True)) == [c_a.id]
        assert list(BoardStage.objects.values_list("id", flat=True)) == [stage_a.id]
        assert Contact.objects.unscoped().filter(id__in=[c_a.id, c_b.id]).count() == 2

    with org_context(org_b):
        assert list(Contact.objects.values_list("id", flat=True)) == [c_b.id]
        assert list(BoardStage.objects.values_list("id", flat=True)) == [stage_b.id]

    assert get_current_org_id() is None


@pytest.mark.django_db
def test_platform_user_without_org_gets_403_and_never_creates_org(two_orgs):
    cp = two_orgs["cp"]
    orgs_before = Organization.objects.count()

    # OrganizationConfigView._get_org ya NO cae a org 1 ni crea Organization implícita
    r_get = cp.get("/api/core/organizacion/")
    r_patch = cp.patch("/api/core/organizacion/", {"nombre": "Secuestrada"}, format="json")
    assert r_get.status_code == 403
    assert r_patch.status_code == 403
    assert Organization.objects.count() == orgs_before

    # Ningún endpoint de negocio de organización acepta organizacion=None
    org_endpoints = [
        "/api/core/roles/",
        "/api/core/departamentos/",
        "/api/core/usuarios/",
        "/api/core/auditoria/",
        "/api/contacts/contactos/",
        "/api/contacts/etiquetas/",
        "/api/contacts/organizaciones-aliadas/",
        "/api/contacts/campos-dinamicos/",
        "/api/contacts/solicitudes-habeas-data/",
        "/api/crm/tableros/",
        "/api/crm/etapas/",
        "/api/crm/casos/",
        "/api/crm/actividades/",
        "/api/crm/notas/",
        "/api/ia/proveedores/",
        "/api/ia/rutas/",
        "/api/ia/prompts/",
        "/api/ia/conocimiento/",
        "/api/ia/uso/",
        "/api/ia/consumo/",
        "/api/ia/reportes/",
        "/api/flujos/flujos/",
        "/api/flujos/ejecuciones/",
        "/api/channels/canales/",
        "/api/channels/capturas/",
        "/api/channels/webhook-logs/",
        "/api/channels/correo/cuentas/",
        "/api/channels/correo/plantillas/",
        "/api/inbox/conversaciones/",
        "/api/inbox/respuestas-rapidas/",
        "/api/inbox/sla-policies/",
        "/api/inbox/acd-rules/",
        "/api/campanas/plantillas/",
        "/api/campanas/campanas/",
        "/api/campanas/secuencias/",
    "/api/campanas/zonas-horarias/",
        "/api/campanas/csat/",
        "/api/campanas/configuracion/",
        "/api/campanas/csat/configuracion/",
        "/api/campanas/reportes/sla/",
        "/api/social/comentarios/",
        "/api/social/reglas/",
        "/api/social/publicaciones/",
    ]
    for url in org_endpoints:
        resp = cp.get(url)
        assert resp.status_code == 403, f"Esperado 403 para admin plataforma en {url}, obtuvo {resp.status_code}"

    # El contexto nunca queda sucio después de peticiones
    assert get_current_org_id() is None


# ---------------------------------------------------------------------------
# 2. Aislamiento CRUD: Org B no ve, edita ni borra objetos de Org A
# ---------------------------------------------------------------------------


def _crear_objetos_org_a(two_orgs) -> dict:
    """Crea un objeto de Org A por cada endpoint de detalle: {prefijo: (id, patch, delete)}."""
    org_a = two_orgs["org_a"]
    admin_a = two_orgs["admin_a"]
    dep_a = two_orgs["dep_a"]

    # Crear objetos de Org A en todos los módulos
    rol_a = Role.objects.create(organizacion=org_a, nombre="Rol Secreto A")
    dep_extra_a = Department.objects.create(organizacion=org_a, nombre="Área Secreta A")
    user_extra_a = User.objects.create_user(
        email="user.extra@orga.org", password="Pass2026!x", organizacion=org_a, rol=rol_a
    )
    audit_a = SecurityAuditLog.objects.create(organizacion=org_a, evento="TEST_A")
    allied_a = AlliedOrganization.objects.create(organizacion=org_a, nombre="Aliada A")
    tag_a = ContactTag.objects.create(organizacion=org_a, nombre="VIP A")
    field_a = CustomFieldDefinition.objects.create(
        organizacion=org_a, clave="campo_a", etiqueta="Campo A"
    )
    contact_a = Contact.objects.create(organizacion=org_a, nombre="Carlos", apellido="OrgA")
    hd_a = HabeasDataRequest.objects.create(
        organizacion=org_a, contacto=contact_a, tipo=HabeasDataRequest.Tipo.EXPORTAR
    )
    board_a = Board.objects.create(organizacion=org_a, nombre="Board A")
    stage_a = BoardStage.objects.create(tablero=board_a, nombre="Inicial A", es_inicial=True)
    act_type_a = ActivityType.objects.create(organizacion=org_a, nombre="Llamada A")
    case_a = Case.objects.create(
        organizacion=org_a, titulo="Caso A", tablero=board_a, etapa=stage_a, contacto=contact_a
    )
    act_a = CaseActivity.objects.create(
        organizacion=org_a,
        caso=case_a,
        tipo=act_type_a,
        resumen="Llamar A",
        fecha_vencimiento=timezone.localdate(),
    )
    note_a = CaseNote.objects.create(organizacion=org_a, caso=case_a, autor=admin_a, cuerpo="Nota A")
    prov_a = AIProviderConfig.objects.create(
        organizacion=org_a, nombre="Prov A", tipo="openai", modelos=["gpt-4o-mini"]
    )
    route_a = AITaskRoute.objects.create(
        organizacion=org_a, funcion="resumen", proveedor=prov_a, modelo="gpt-4o-mini"
    )
    prompt_a = AIPrompt.objects.create(
        organizacion=org_a, clave="prompt-a", nombre="Prompt A", contenido="Hola"
    )
    doc_a = KnowledgeDocument.objects.create(
        organizacion=org_a, titulo="Doc Secreto A", contenido="Información privada A"
    )
    ch_a = Channel.objects.create(
        organizacion=org_a, nombre="WA Org A", tipo=Channel.TipoCanal.WHATSAPP_CLOUD, external_id="wa_a_1"
    )
    cap_a = OutboundCapture.objects.create(
        organizacion=org_a, canal=ch_a, destinatario="50370001111"
    )
    wh_log_a = WebhookEventLog.objects.create(
        organizacion=org_a, canal=ch_a, proveedor="meta", tipo_evento="msg"
    )
    email_ch_a = Channel.objects.create(
        organizacion=org_a, nombre="Email A", tipo=Channel.TipoCanal.EMAIL, external_id="info@orga.org"
    )
    email_acc_a = EmailAccount.objects.create(
        organizacion=org_a, canal=email_ch_a, direccion_correo="info@orga.org"
    )
    email_tpl_a = EmailTemplate.objects.create(
        organizacion=org_a, nombre="Plantilla Email A", asunto="Hola"
    )
    report_a = AIReport.objects.create(
        organizacion=org_a,
        canal=ch_a,
        desde=timezone.localdate() - timedelta(days=7),
        hasta=timezone.localdate(),
    )
    flow_a = Flow.objects.create(organizacion=org_a, nombre="Flujo A")
    fv_a = FlowVersion.objects.create(
        flow=flow_a,
        numero=1,
        grafo={"nodes": [{"id": "t", "type": "trigger", "data": {"tipo": "mensaje_entrante"}}], "edges": []},
    )
    run_a = FlowRun.objects.create(flow=flow_a, version=fv_a)
    sla_a = SLAPolicy.objects.create(organizacion=org_a, nombre="SLA A")
    acd_a = ACDRule.objects.create(organizacion=org_a, nombre="ACD A", departamento=dep_a)
    conv_a = Conversation.objects.create(
        organizacion=org_a, canal=ch_a, contacto_external_id="50379990001"
    )
    qr_a = QuickReply.objects.create(
        organizacion=org_a, atajo="hola_a", titulo="Hola A", contenido="Texto A"
    )
    tpl_a = Template.objects.create(
        organizacion=org_a, canal=ch_a, nombre="tpl_a", idioma="es", cuerpo="Hola A"
    )
    camp_a = Campaign.objects.create(
        organizacion=org_a, nombre="Campaña A", canal=ch_a, plantilla=tpl_a
    )
    seq_a = Sequence.objects.create(organizacion=org_a, nombre="Secuencia A", canal=ch_a)
    zona_a = ZonaHorariaRegla.objects.create(organizacion=org_a, pais="Pais A", zona_horaria="America/El_Salvador")
    social_ch_a = Channel.objects.create(
        organizacion=org_a, nombre="IG A", tipo=Channel.TipoCanal.INSTAGRAM, external_id="ig_a_1"
    )
    comment_a = Comment.objects.create(
        organizacion=org_a, canal=social_ch_a, external_id="cmt_a_1", texto="Comentario A"
    )
    rule_a = CommentRule.objects.create(organizacion=org_a, nombre="Regla A")
    post_a = ScheduledPost.objects.create(organizacion=org_a, canal=social_ch_a, texto="Post A")

    return {
        "/api/core/roles/": (rol_a.id, True, True),
        "/api/core/departamentos/": (dep_extra_a.id, True, True),
        "/api/core/usuarios/": (user_extra_a.id, True, True),
        "/api/core/auditoria/": (audit_a.id, False, False),
        "/api/contacts/organizaciones-aliadas/": (allied_a.id, True, True),
        "/api/contacts/etiquetas/": (tag_a.id, True, True),
        "/api/contacts/campos-dinamicos/": (field_a.id, True, True),
        "/api/contacts/contactos/": (contact_a.id, True, True),
        "/api/contacts/solicitudes-habeas-data/": (hd_a.id, False, False),
        "/api/crm/tableros/": (board_a.id, True, True),
        "/api/crm/etapas/": (stage_a.id, True, True),
        "/api/crm/tipos-actividad/": (act_type_a.id, True, True),
        "/api/crm/casos/": (case_a.id, True, True),
        "/api/crm/actividades/": (act_a.id, True, True),
        "/api/crm/notas/": (note_a.id, True, True),
        "/api/ia/proveedores/": (prov_a.id, True, True),
        "/api/ia/rutas/": (route_a.id, True, True),
        "/api/ia/prompts/": (prompt_a.id, True, True),
        "/api/ia/conocimiento/": (doc_a.id, True, True),
        "/api/ia/reportes/": (report_a.id, False, False),
        "/api/flujos/flujos/": (flow_a.id, True, True),
        "/api/flujos/ejecuciones/": (run_a.id, False, False),
        "/api/channels/canales/": (ch_a.id, True, True),
        "/api/channels/capturas/": (cap_a.id, False, False),
        "/api/channels/webhook-logs/": (wh_log_a.id, False, False),
        "/api/channels/correo/cuentas/": (email_acc_a.id, True, True),
        "/api/channels/correo/plantillas/": (email_tpl_a.id, True, True),
        "/api/inbox/conversaciones/": (conv_a.id, True, True),
        "/api/inbox/respuestas-rapidas/": (qr_a.id, True, True),
        "/api/inbox/sla-policies/": (sla_a.id, True, True),
        "/api/inbox/acd-rules/": (acd_a.id, True, True),
        "/api/campanas/plantillas/": (tpl_a.id, False, False),
        "/api/campanas/campanas/": (camp_a.id, True, True),
        "/api/campanas/secuencias/": (seq_a.id, True, True),
        "/api/campanas/zonas-horarias/": (zona_a.id, True, True),
        "/api/social/comentarios/": (comment_a.id, False, False),
        "/api/social/reglas/": (rule_a.id, True, True),
        "/api/social/publicaciones/": (post_a.id, True, True),
    }


OBJETIVOS = [
    "/api/core/roles/",
    "/api/core/departamentos/",
    "/api/core/usuarios/",
    "/api/core/auditoria/",
    "/api/contacts/organizaciones-aliadas/",
    "/api/contacts/etiquetas/",
    "/api/contacts/campos-dinamicos/",
    "/api/contacts/contactos/",
    "/api/contacts/solicitudes-habeas-data/",
    "/api/crm/tableros/",
    "/api/crm/etapas/",
    "/api/crm/tipos-actividad/",
    "/api/crm/casos/",
    "/api/crm/actividades/",
    "/api/crm/notas/",
    "/api/ia/proveedores/",
    "/api/ia/rutas/",
    "/api/ia/prompts/",
    "/api/ia/conocimiento/",
    "/api/ia/reportes/",
    "/api/flujos/flujos/",
    "/api/flujos/ejecuciones/",
    "/api/channels/canales/",
    "/api/channels/capturas/",
    "/api/channels/webhook-logs/",
    "/api/channels/correo/cuentas/",
    "/api/channels/correo/plantillas/",
    "/api/inbox/conversaciones/",
    "/api/inbox/respuestas-rapidas/",
    "/api/inbox/sla-policies/",
    "/api/inbox/acd-rules/",
    "/api/campanas/plantillas/",
    "/api/campanas/campanas/",
    "/api/campanas/secuencias/",
    "/api/campanas/zonas-horarias/",
    "/api/social/comentarios/",
    "/api/social/reglas/",
    "/api/social/publicaciones/",
]


@pytest.fixture
def objetos_a(two_orgs):
    return _crear_objetos_org_a(two_orgs)


@pytest.mark.parametrize("prefijo", OBJETIVOS)
@pytest.mark.django_db
def test_org_b_no_lee_edita_ni_borra_objetos_de_a(two_orgs, objetos_a, prefijo):
    """Cada endpoint de detalle de la tabla de la fase 0: Org B recibe 404 en GET, PATCH y DELETE."""
    cb = two_orgs["cb"]
    pk, can_patch, can_delete = objetos_a[prefijo]
    url = f"{prefijo}{pk}/"
    assert cb.get(url).status_code == 404, f"GET {url} filtró datos a Org B"
    if can_patch:
        assert cb.patch(url, {}, format="json").status_code == 404, f"PATCH {url} permitió acceso a Org B"
    if can_delete:
        assert cb.delete(url).status_code == 404, f"DELETE {url} permitió borrado a Org B"
    # El dueño sigue viendo el objeto (la prueba no pasa por un 404 genérico).
    if prefijo not in SIN_LECTURA_PROPIETARIO:
        assert two_orgs["ca"].get(url).status_code == 200, f"{url} no es visible para su propia organización"


# Detalle sin lectura directa para el propietario en la API.
SIN_LECTURA_PROPIETARIO: set[str] = set()


@pytest.mark.django_db
def test_org_b_no_ve_objetos_de_a_en_listados(two_orgs, objetos_a):
    cb = two_orgs["cb"]
    for prefijo, (pk, _, _) in objetos_a.items():
        r = cb.get(prefijo)
        assert r.status_code == 200, prefijo
        filas = r.data["results"] if isinstance(r.data, dict) and "results" in r.data else r.data
        assert pk not in [f["id"] for f in filas], f"{prefijo} lista el objeto {pk} de Org A a Org B"


@pytest.mark.django_db
def test_acciones_de_detalle_no_alcanzan_objetos_de_otra_organizacion(two_orgs, objetos_a):
    """Cada @action de detalle (resolver, publicar, restaurar...) responde 404/405 a Org B, nunca 200/400/403/500."""
    import re

    from django.urls import get_resolver

    rutas = []

    def recorrer(patrones, base=""):
        for pt in patrones:
            ruta = base + str(pt.pattern)
            if hasattr(pt, "url_patterns"):
                recorrer(pt.url_patterns, ruta)
            elif m := re.match(r"^(.*?)\(\?P<pk>[^)]*\)/([\w-]+)/\$$", ruta):
                rutas.append(("/" + m.group(1).replace("^", ""), m.group(2)))

    recorrer(get_resolver().url_patterns)
    ejercidas = 0
    for prefijo, accion in rutas:
        if prefijo not in objetos_a:
            continue
        url = f"{prefijo}{objetos_a[prefijo][0]}/{accion}/"
        for metodo in ("get", "post"):
            codigo = getattr(two_orgs["cb"], metodo)(url, {}, format="json").status_code
            assert codigo in (404, 405), f"{metodo.upper()} {url} -> {codigo} para Org B"
        ejercidas += 1
    assert ejercidas >= 20, "el escáner de acciones de detalle dejó de encontrar rutas"


@pytest.mark.django_db
def test_todo_endpoint_de_detalle_esta_en_la_tabla_de_aislamiento():
    """Un ViewSet nuevo con detalle por pk debe añadirse a OBJETIVOS (o a EXENTOS con motivo)."""
    from django.urls import get_resolver

    EXENTOS = {"/api/plataforma/organizaciones/"}  # solo es_admin_plataforma + TOTP (test_plataforma_api)
    prefijos = set()

    def recorrer(patrones, base=""):
        for pt in patrones:
            ruta = base + str(pt.pattern)
            if hasattr(pt, "url_patterns"):
                recorrer(pt.url_patterns, ruta)
            elif "(?P<pk>" in ruta and ruta.endswith("/$"):
                prefijos.add("/" + ruta.split("(?P<pk>")[0].replace("^", ""))

    recorrer(get_resolver().url_patterns)
    faltan = {p for p in prefijos if p.startswith("/api/") and p not in OBJETIVOS and p not in EXENTOS}
    assert not faltan, f"Endpoints de detalle sin prueba de aislamiento: {sorted(faltan)}"


# ---------------------------------------------------------------------------
# 3. Bloqueo de organizaciones suspendidas (login, refresh, JWT API, SSE, webhooks)
# ---------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_suspended_org_blocked_in_login_refresh_api_and_sse(two_orgs):
    org_a = two_orgs["org_a"]
    admin_a = two_orgs["admin_a"]

    # Login OK mientras está activa
    anon = _client()
    r_login = anon.post(
        "/api/core/auth/login/",
        {"email": admin_a.email, "password": "Password2026!A"},
        format="json",
    )
    assert r_login.status_code == 200
    access = r_login.data["access"]
    refresh = r_login.data["refresh"]

    # Suspender organización A
    org_a.estado = Organization.Estado.SUSPENDIDA
    org_a.save(update_fields=["estado"])

    # 1. Login rechazado con 403 y auditado
    r_login_susp = anon.post(
        "/api/core/auth/login/",
        {"email": admin_a.email, "password": "Password2026!A"},
        format="json",
    )
    assert r_login_susp.status_code == 403
    assert SecurityAuditLog.objects.filter(
        organizacion=org_a, evento="LOGIN_ORG_SUSPENDED", exito=False
    ).exists()

    # 2. Refresh JWT rechazado con 403
    r_ref_susp = anon.post("/api/core/auth/refresh/", {"refresh": refresh}, format="json")
    assert r_ref_susp.status_code == 403
    assert SecurityAuditLog.objects.filter(
        organizacion=org_a, evento="REFRESH_ORG_SUSPENDED", exito=False
    ).exists()

    # 3. API autenticada con access token ya emitido -> 403
    jwt_cli = APIClient()
    jwt_cli.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert jwt_cli.get("/api/core/auth/me/").status_code == 403
    assert jwt_cli.get("/api/contacts/contactos/").status_code == 403

    # 4. Stream SSE -> 403
    rf = RequestFactory()
    sse_req = rf.get("/api/inbox/stream/", HTTP_AUTHORIZATION=f"Bearer {access}")
    sse_resp = asyncio.run(inbox_sse_stream_view(sse_req))
    assert sse_resp.status_code == 403


@pytest.mark.django_db
def test_suspended_org_blocked_in_all_webhooks(two_orgs):
    org_a = two_orgs["org_a"]

    ch_meta = Channel(
        organizacion=org_a,
        nombre="WA Suspendida",
        tipo=Channel.TipoCanal.WHATSAPP_CLOUD,
        external_id="wa_susp_1",
    )
    ch_meta.app_secret = "meta-sec"
    ch_meta.verify_token = "meta-ver"
    ch_meta.save()

    ch_evo = Channel(
        organizacion=org_a,
        nombre="Evo Suspendida",
        tipo=Channel.TipoCanal.WHATSAPP_QR,
    )
    ch_evo.app_secret = "evo-sec"
    ch_evo.save()

    ch_web = Channel.objects.create(
        organizacion=org_a, nombre="Web Suspendida", tipo=Channel.TipoCanal.WEBCHAT
    )

    ch_tg = Channel(
        organizacion=org_a, nombre="TG Suspendida", tipo=Channel.TipoCanal.TELEGRAM
    )
    ch_tg.app_secret = "tg-sec"
    ch_tg.save()

    ch_mail = Channel(
        organizacion=org_a, nombre="Mail Suspendida", tipo=Channel.TipoCanal.EMAIL
    )
    ch_mail.app_secret = "mail-sec"
    ch_mail.save()
    EmailAccount.objects.create(
        organizacion=org_a, canal=ch_mail, direccion_correo="susp@orga.org"
    )

    org_a.estado = Organization.Estado.SUSPENDIDA
    org_a.save(update_fields=["estado"])

    anon = _client()
    # Meta GET & POST
    assert (
        anon.get(
            f"/api/channels/webhooks/meta/{ch_meta.webhook_public_token}/",
            {"hub.mode": "subscribe", "hub.verify_token": "meta-ver", "hub.challenge": "123"},
        ).status_code
        == 403
    )
    raw = json.dumps({"object": "whatsapp_business_account", "entry": []}).encode()
    assert (
        anon.post(
            f"/api/channels/webhooks/meta/{ch_meta.webhook_public_token}/",
            data=raw,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(raw, "meta-sec"),
        ).status_code
        == 403
    )
    # Evolution POST
    assert (
        anon.post(
            f"/api/channels/webhooks/evolution/{ch_evo.webhook_public_token}/",
            data=b'{"event":"messages.upsert","data":{}}',
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(
                b'{"event":"messages.upsert","data":{}}', "evo-sec"
            ),
        ).status_code
        == 403
    )
    # Webchat POST & GET
    assert (
        anon.post(
            f"/api/channels/webhooks/webchat/{ch_web.webhook_public_token}/mensaje/",
            {"session_id": "s1", "contenido": "Hola"},
            format="json",
        ).status_code
        == 403
    )
    assert (
        anon.get(
            f"/api/channels/webhooks/webchat/{ch_web.webhook_public_token}/mensajes/",
            {"session_id": "s1"},
        ).status_code
        == 403
    )
    # Telegram POST
    assert (
        anon.post(
            f"/api/channels/webhooks/telegram/{ch_tg.webhook_public_token}/",
            data=b'{"update_id":1}',
            content_type="application/json",
            HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="tg-sec",
        ).status_code
        == 403
    )
    # Email push GET & POST
    assert (
        anon.get(
            f"/api/channels/webhooks/email/{ch_mail.webhook_public_token}/",
            {"validationToken": "tok-1"},
        ).status_code
        == 403
    )
    assert (
        anon.post(
            f"/api/channels/webhooks/email/{ch_mail.webhook_public_token}/",
            data=b'{"value":[{"clientState":"mail-sec"}]}',
            content_type="application/json",
        ).status_code
        == 403
    )
    assert Conversation.objects.filter(organizacion=org_a).count() == 0


# ---------------------------------------------------------------------------
# 4. MetaWebhookView exige webhook_token + camino de migración
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_meta_webhook_requires_token_and_migration_path(two_orgs, settings):
    org_a, org_b = two_orgs["org_a"], two_orgs["org_b"]

    ch_a = Channel(
        organizacion=org_a,
        nombre="WA A",
        tipo=Channel.TipoCanal.WHATSAPP_CLOUD,
        external_id="phone_a_900",
    )
    ch_a.app_secret = "secret-a"
    ch_a.verify_token = "verify-a"
    ch_a.save()

    ch_b = Channel(
        organizacion=org_b,
        nombre="WA B",
        tipo=Channel.TipoCanal.WHATSAPP_CLOUD,
        external_id="phone_b_900",
    )
    ch_b.app_secret = "secret-b"
    ch_b.verify_token = "verify-b"
    ch_b.save()

    anon = _client()
    payload_b = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "waba_b",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "metadata": {"phone_number_id": "phone_b_900"},
                            "contacts": [{"wa_id": "50371110002", "profile": {"name": "Luis"}}],
                            "messages": [
                                {
                                    "id": "wamid.cross.01",
                                    "from": "50371110002",
                                    "timestamp": "1733350000",
                                    "type": "text",
                                    "text": {"body": "Intento cruce"},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    raw_b = json.dumps(payload_b).encode()

    # 1. Sin webhook_token -> 404 en GET y POST, y NO crea logs huérfanos con organizacion=None
    assert (
        anon.get(
            "/api/channels/webhooks/meta/",
            {"hub.mode": "subscribe", "hub.verify_token": "verify-a", "hub.challenge": "ch1"},
        ).status_code
        == 404
    )
    assert (
        anon.post(
            "/api/channels/webhooks/meta/",
            data=raw_b,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(raw_b, "secret-b"),
        ).status_code
        == 404
    )
    assert WebhookEventLog.objects.unscoped().filter(organizacion__isnull=True).count() == 0

    # 2. Incluso si META_WEBHOOK_ALLOW_LEGACY_SINGLE_ORG=True, con 2 organizaciones se rechaza!
    settings.META_WEBHOOK_ALLOW_LEGACY_SINGLE_ORG = True
    assert (
        anon.get(
            "/api/channels/webhooks/meta/",
            {"hub.mode": "subscribe", "hub.verify_token": "verify-a", "hub.challenge": "ch1"},
        ).status_code
        == 404
    )

    # 3. Token de Org A nunca crea mensajes en Org B (firma de B falla en canal A y viceversa)
    r_cross = anon.post(
        f"/api/channels/webhooks/meta/{ch_a.webhook_public_token}/",
        data=raw_b,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(raw_b, "secret-b"),
    )
    assert r_cross.status_code == 403
    assert Conversation.objects.filter(organizacion=org_b).count() == 0

    # Incluso con firma de A pero payload con external_id de B, el mensaje se queda en canal A (NO cruza a B)
    r_same_sig = anon.post(
        f"/api/channels/webhooks/meta/{ch_a.webhook_public_token}/",
        data=raw_b,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=compute_meta_hmac_signature(raw_b, "secret-a"),
    )
    assert r_same_sig.status_code == 200
    assert Conversation.objects.filter(organizacion=org_b).count() == 0
    assert Conversation.objects.filter(organizacion=org_a, canal=ch_a).count() == 1

    # 4. Comando de migración regenera tokens vacíos y muestra URLs tokenizadas
    Channel.objects.unscoped().filter(pk=ch_a.pk).update(webhook_public_token="")
    out = StringIO()
    call_command("migrar_webhooks_meta", base_url="https://api.cible.org", stdout=out)
    ch_a.refresh_from_db()
    assert ch_a.webhook_public_token != ""
    assert f"https://api.cible.org/api/channels/webhooks/meta/{ch_a.webhook_public_token}/" in out.getvalue()


@pytest.mark.django_db
def test_meta_webhook_legacy_single_org_migration_mode(settings):
    call_command("seed_permisos")
    org = Organization.objects.first()
    assert Organization.objects.count() == 1
    ch = Channel(
        organizacion=org,
        nombre="WA Legacy",
        tipo=Channel.TipoCanal.WHATSAPP_CLOUD,
        external_id="legacy_phone_1",
    )
    ch.app_secret = "legacy-sec"
    ch.verify_token = "legacy-ver"
    ch.save()

    settings.META_WEBHOOK_ALLOW_LEGACY_SINGLE_ORG = True
    anon = _client()
    r = anon.get(
        "/api/channels/webhooks/meta/",
        {"hub.mode": "subscribe", "hub.verify_token": "legacy-ver", "hub.challenge": "ok_legacy"},
    )
    assert r.status_code == 200
    assert r.content.decode() == "ok_legacy"


# ---------------------------------------------------------------------------
# 5. Evolution compartido: prefijo obligatorio y anti-secuestro
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_evolution_shared_instance_hijack_prevented(two_orgs):
    ca, cb = two_orgs["ca"], two_orgs["cb"]
    org_a, org_b = two_orgs["org_a"], two_orgs["org_b"]

    # Org A crea canal WhatsApp QR en Evolution compartido -> backend genera org_<id>_ch_<id>
    r_a = ca.post(
        "/api/channels/canales/",
        {"nombre": "WA QR Org A", "tipo": "whatsapp_qr"},
        format="json",
    )
    assert r_a.status_code == 201
    ch_a = Channel.objects.get(pk=r_a.data["id"])
    assert ch_a.external_id == f"org_{org_a.id}_ch_{ch_a.id}"

    # Org B intenta crear un canal apuntando al external_id de Org A -> 400
    r_hijack = cb.post(
        "/api/channels/canales/",
        {
            "nombre": "WA Hijack",
            "tipo": "whatsapp_qr",
            "external_id": ch_a.external_id,
        },
        format="json",
    )
    assert r_hijack.status_code == 400
    assert "external_id" in r_hijack.data["errors"]

    # Org B crea su propio canal y luego intenta cambiar su external_id por PATCH -> 400
    r_b = cb.post(
        "/api/channels/canales/",
        {"nombre": "WA QR Org B", "tipo": "whatsapp_qr"},
        format="json",
    )
    assert r_b.status_code == 201
    ch_b = Channel.objects.get(pk=r_b.data["id"])
    assert ch_b.external_id == f"org_{org_b.id}_ch_{ch_b.id}"

    r_patch_b = cb.patch(
        f"/api/channels/canales/{ch_b.id}/",
        {"external_id": ch_a.external_id},
        format="json",
    )
    assert r_patch_b.status_code == 400

    # Constraint en BD impide duplicados (tipo, external_id) no vacíos
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Channel.objects.create(
                organizacion=org_b,
                nombre="Duplicado BD",
                tipo=Channel.TipoCanal.WHATSAPP_QR,
                external_id=ch_a.external_id,
            )

    # Defensa en profundidad en EvolutionAPIClient: nunca sobrescribe webhook de instancia ajena
    class _Fake403Client:
        def request(self, *args, **kwargs):
            raise EvolutionAPIError("403 Forbidden")

    client_b = EvolutionAPIClient(ch_b, http_client=_Fake403Client())
    client_b.instance_name = ch_a.external_id  # simular manipulación interna
    with pytest.raises(EvolutionAPIError, match="no autorizado"):
        client_b.create_instance(webhook_url="https://attacker.example/hook")


# ---------------------------------------------------------------------------
# 6. Django Admin (/admin/), seed_admin, PermissionCatalogView y RoleSerializer
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_django_admin_seed_admin_and_platform_permissions(two_orgs):
    org_a = two_orgs["org_a"]
    platform = two_orgs["platform"]
    rf = RequestFactory()

    # Admin de organización con is_staff=True e is_superuser=True NO entra a /admin/
    org_super = User.objects.create_user(
        email="super.orga@orga.org",
        password="Password2026!Z",
        organizacion=org_a,
        is_staff=True,
        is_superuser=True,
    )
    req_org = rf.get("/admin/")
    req_org.user = org_super
    assert admin.site.has_permission(req_org) is False

    # Admin de plataforma SÍ entra a /admin/
    req_plat = rf.get("/admin/")
    req_plat.user = platform
    assert admin.site.has_permission(req_plat) is True

    # seed_admin crea admin de organización con is_staff=False y NO sobrescribe admin de plataforma
    call_command(
        "seed_admin",
        email="nuevo.admin@orga.org",
        password="SeedPassword2026!",
        organizacion=org_a.slug,
    )
    created_org_admin = User.objects.get(email="nuevo.admin@orga.org")
    assert created_org_admin.organizacion_id == org_a.id
    assert created_org_admin.is_staff is False
    assert created_org_admin.is_superuser is True

    call_command("seed_admin", email=platform.email, organizacion=org_a.slug)
    platform.refresh_from_db()
    assert platform.organizacion_id is None
    assert platform.es_admin_plataforma is True

    # PermissionCatalogView oculta core:respaldo:ver y RoleSerializer rechaza asignarlo
    ca = two_orgs["ca"]
    r_cat = ca.get("/api/core/permisos/")
    assert r_cat.status_code == 200
    codigos = {p["codigo"] for p in r_cat.data}
    assert "core:respaldo:ver" not in codigos

    r_role = ca.post(
        "/api/core/roles/",
        {"nombre": "Rol Escalado", "permisos_codigos": ["core:respaldo:ver"]},
        format="json",
    )
    assert r_role.status_code == 400


# ---------------------------------------------------------------------------
# 7. Fugas en Flows (ProcesarEventoView, RealIO, validar_grafo)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_flows_cross_org_procesar_evento_real_io_and_graph_validation(two_orgs, settings):
    settings.FLOWS_SYNC = True
    org_a, org_b = two_orgs["org_a"], two_orgs["org_b"]
    dep_a, dep_b = two_orgs["dep_a"], two_orgs["dep_b"]
    cb = two_orgs["cb"]

    ch_a = Channel.objects.create(
        organizacion=org_a, nombre="WA A Flow", tipo=Channel.TipoCanal.WEBCHAT
    )
    conv_a = Conversation.objects.create(
        organizacion=org_a, canal=ch_a, contacto_external_id="visitor_a"
    )
    contact_a = Contact.objects.create(organizacion=org_a, nombre="Víctima", apellido="OrgA")

    # 1. Org B intenta publicar flujo con nodo derivar apuntando a dep_a -> 400
    r_fl = cb.post("/api/flujos/flujos/", {"nombre": "Flujo Malicioso B"}, format="json")
    assert r_fl.status_code == 201
    fid = r_fl.data["id"]
    grafo_cross_dep = {
        "nodes": [
            {"id": "t", "type": "trigger", "data": {"tipo": "mensaje_entrante"}},
            {"id": "d", "type": "derivar", "data": {"area_id": dep_a.id, "mensaje": "Hack"}},
        ],
        "edges": [{"id": "e1", "source": "t", "target": "d"}],
    }
    cb.post(f"/api/flujos/flujos/{fid}/versiones/", {"grafo": grafo_cross_dep}, format="json")
    r_pub_bad = cb.post(f"/api/flujos/flujos/{fid}/versiones/2/publicar/")
    assert r_pub_bad.status_code == 400

    # Publicar flujo válido de Org B (con dep_b)
    grafo_ok_b = {
        "nodes": [
            {"id": "t", "type": "trigger", "data": {"tipo": "mensaje_entrante"}},
            {"id": "e", "type": "etiqueta", "data": {"etiqueta": "hacked_by_b"}},
            {"id": "d", "type": "derivar", "data": {"area_id": dep_b.id, "mensaje": "B"}},
        ],
        "edges": [
            {"id": "e1", "source": "t", "target": "e"},
            {"id": "e2", "source": "e", "target": "d"},
        ],
    }
    cb.post(f"/api/flujos/flujos/{fid}/versiones/", {"grafo": grafo_ok_b}, format="json")
    assert cb.post(f"/api/flujos/flujos/{fid}/versiones/3/publicar/").status_code == 200

    # 2. ProcesarEventoView rechaza contacto_id o conversacion_id de Org A con 404
    r_ev_c = cb.post(
        "/api/flujos/procesar-evento/",
        {"tipo": "mensaje", "texto": "hola", "contacto_id": contact_a.id},
        format="json",
    )
    assert r_ev_c.status_code == 404
    r_ev_conv = cb.post(
        "/api/flujos/procesar-evento/",
        {"tipo": "mensaje", "texto": "hola", "conversacion_id": conv_a.id},
        format="json",
    )
    assert r_ev_conv.status_code == 404
    assert contact_a.etiquetas.count() == 0
    assert Message.objects.filter(conversacion=conv_a).count() == 0

    # 3. Defensa en profundidad en servicios llamados por RealIO
    etiquetar_contacto(contact_a.id, "desde_b", organizacion_id=org_b.id)
    assert contact_a.etiquetas.count() == 0

    with pytest.raises(Conversation.DoesNotExist):
        enviar_mensaje_flujo(conv_a.id, "Inyección", organizacion_id=org_b.id)
    with pytest.raises(Conversation.DoesNotExist):
        derivar_conversacion(conv_a.id, dep_b.id, organizacion_id=org_b.id)


# ---------------------------------------------------------------------------
# 8. Validaciones cruzadas en SequenceStep, Case y Conversation
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_cross_org_fk_validations_in_campaigns_crm_inbox(two_orgs):
    org_a, org_b = two_orgs["org_a"], two_orgs["org_b"]
    cb = two_orgs["cb"]

    ch_a = Channel.objects.create(
        organizacion=org_a, nombre="WA A", tipo=Channel.TipoCanal.WHATSAPP_CLOUD, external_id="wa_fk_a"
    )
    ch_b = Channel.objects.create(
        organizacion=org_b, nombre="WA B", tipo=Channel.TipoCanal.WHATSAPP_CLOUD, external_id="wa_fk_b"
    )
    tpl_a = Template.objects.create(
        organizacion=org_a, canal=ch_a, nombre="tpl_org_a", idioma="es", cuerpo="Privada A"
    )
    contact_a = Contact.objects.create(organizacion=org_a, nombre="Contacto A")
    conv_a = Conversation.objects.create(
        organizacion=org_a, canal=ch_a, contacto_external_id="ext_a"
    )

    # 1. SequenceStepSerializer rechaza plantilla de Org A
    r_seq = cb.post(
        "/api/campanas/secuencias/",
        {
            "nombre": "Secuencia B",
            "canal": ch_b.id,
            "activa": True,
            "pasos": [{"orden": 1, "espera_horas": 1, "plantilla": tpl_a.id, "mensaje": ""}],
        },
        format="json",
    )
    assert r_seq.status_code == 400

    # 2. CaseSerializer rechaza conversacion_id de Org A
    board_b = Board.objects.create(organizacion=org_b, nombre="Tablero B")
    stage_b = BoardStage.objects.create(tablero=board_b, nombre="Etapa B", es_inicial=True)
    contact_b = Contact.objects.create(organizacion=org_b, nombre="Contacto B")
    r_case = cb.post(
        "/api/crm/casos/",
        {
            "titulo": "Caso con conv ajena",
            "tablero": board_b.id,
            "etapa": stage_b.id,
            "contacto": contact_b.id,
            "conversacion_id": conv_a.id,
        },
        format="json",
    )
    assert r_case.status_code == 400

    # 3. ConversationSerializer rechaza contacto_id_ref de Org A
    r_conv = cb.post(
        "/api/inbox/conversaciones/",
        {
            "canal": ch_b.id,
            "contacto_external_id": "50370009999",
            "contacto_id_ref": contact_a.id,
        },
        format="json",
    )
    assert r_conv.status_code == 400


# ---------------------------------------------------------------------------
# 9. EmailPushWebhookView validación criptográfica
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_email_push_webhook_validates_token_and_secret(two_orgs):
    org_a = two_orgs["org_a"]
    ch = Channel(
        organizacion=org_a,
        nombre="Correo Push A",
        tipo=Channel.TipoCanal.EMAIL,
        external_id="push@orga.org",
    )
    ch.app_secret = "graph-client-state-secret"
    ch.save()
    EmailAccount.objects.create(organizacion=org_a, canal=ch, direccion_correo="push@orga.org")

    anon = _client()
    # Token inexistente con validationToken -> 404 (no hace eco)
    assert (
        anon.get("/api/channels/webhooks/email/token-inexistente/", {"validationToken": "echo-me"}).status_code
        == 404
    )
    # Token válido con validationToken -> 200
    r_val = anon.get(
        f"/api/channels/webhooks/email/{ch.webhook_public_token}/",
        {"validationToken": "graph-ok-123"},
    )
    assert r_val.status_code == 200 and r_val.content.decode() == "graph-ok-123"

    # POST sin secreto/clientState -> 403 y firma_valida=False
    r_bad = anon.post(
        f"/api/channels/webhooks/email/{ch.webhook_public_token}/",
        data=b'{"value":[{"clientState":"incorrecto"}]}',
        content_type="application/json",
    )
    assert r_bad.status_code == 403
    assert WebhookEventLog.objects.filter(canal=ch, firma_valida=False).exists()

    # POST con clientState válido -> 200
    r_ok = anon.post(
        f"/api/channels/webhooks/email/{ch.webhook_public_token}/",
        data=b'{"value":[{"clientState":"graph-client-state-secret"}]}',
        content_type="application/json",
    )
    assert r_ok.status_code == 200
    assert r_ok.data["queued"] is True


# ---------------------------------------------------------------------------
# 10. SSE, Caché/Throttles, RAG, Media y Tareas Procrastinate
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_sse_cache_throttle_and_rag_isolation(two_orgs, django_capture_on_commit_callbacks):
    org_a, org_b = two_orgs["org_a"], two_orgs["org_b"]
    ca, cb = two_orgs["ca"], two_orgs["cb"]

    # 1. SSE: eventos de A nunca llegan al suscriptor de B y _event_visible_to_user verifica organizacion_id
    q_a, unsub_a = subscribe_local(org_a.id)
    q_b, unsub_b = subscribe_local(org_b.id)
    try:
        with django_capture_on_commit_callbacks(execute=True):
            publish_inbox_event(org_a.id, "message.created", {"conversacion_id": 10, "mensaje_id": 1})
        ev_a = q_a.get_nowait()
        assert ev_a["organizacion_id"] == org_a.id
        assert q_b.empty()
        assert (
            _event_visible_to_user(
                ev_a, organizacion_id=org_b.id, user_id=999, can_view_all=True, dept_ids=set()
            )
            is False
        )
        assert (
            _event_visible_to_user(
                ev_a, organizacion_id=org_a.id, user_id=999, can_view_all=True, dept_ids=set()
            )
            is True
        )
    finally:
        unsub_a()
        unsub_b()

    # 2. Caché aislada por organización y throttles separados por token
    cache_a = OrgCache(org_a)
    cache_b = OrgCache(org_b)
    cache_a.set("resumen", {"dato": "secreto_a"}, timeout=60)
    assert cache_a.get("resumen") == {"dato": "secreto_a"}
    assert cache_b.get("resumen") is None

    rf = RequestFactory()
    req = rf.post("/api/channels/webhooks/meta/tok_a/")
    throttle = WebhookRateThrottle()

    class _V:
        def __init__(self, tok):
            self.kwargs = {"webhook_token": tok}

    key_a = throttle.get_cache_key(req, _V("tok_org_a"))
    key_b = throttle.get_cache_key(req, _V("tok_org_b"))
    assert key_a != key_b

    # 3. RAG: Org B nunca recibe fragmentos indexados por Org A
    for org in (org_a, org_b):
        prov = AIProviderConfig.objects.create(
            organizacion=org, nombre="OpenAI", tipo="openai", modelos=["text-embedding-3-small"]
        )
        AITaskRoute.objects.create(
            organizacion=org, funcion="embeddings", proveedor=prov, modelo="text-embedding-3-small"
        )
    r_doc_a = ca.post(
        "/api/ia/conocimiento/",
        {"titulo": "Política Secreta A", "contenido": "Clave confidencial alpha-omega-999 de Org A"},
        format="json",
    )
    assert r_doc_a.status_code == 201
    assert KnowledgeChunk.objects.unscoped().filter(documento__organizacion=org_a).exists()

    r_search_b = cb.post(
        "/api/ia/conocimiento/buscar/",
        {"consulta": "alpha-omega-999", "k": 5},
        format="json",
    )
    assert r_search_b.status_code == 200
    assert r_search_b.data["resultados"] == []

    # RAG también rechaza organización suspendida
    org_a.estado = Organization.Estado.SUSPENDIDA
    org_a.save(update_fields=["estado"])
    with pytest.raises(AIError):
        ai_services.buscar_conocimiento(org_a, "alpha-omega-999")


@pytest.mark.django_db
def test_media_org_prefix_and_protected_inbox_attachments(two_orgs, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    settings.DEBUG = True

    org_a = two_orgs["org_a"]
    ca, cb = two_orgs["ca"], two_orgs["cb"]

    # 1. Prefijo org_<id>/ en branding, avatar, social y adjuntos de correo
    r_brand = ca.patch(
        "/api/core/organizacion/",
        {"logo_claro": SimpleUploadedFile("logo.png", TINY_PNG, content_type="image/png")},
        format="multipart",
    )
    assert r_brand.status_code == 200
    org_a.refresh_from_db()
    assert org_a.logo_claro.name.startswith(f"org_{org_a.id}/branding/")

    ch_social = Channel.objects.create(
        organizacion=org_a, nombre="IG Media", tipo=Channel.TipoCanal.INSTAGRAM, external_id="ig_med_1"
    )
    post = ScheduledPost.objects.create(
        organizacion=org_a,
        canal=ch_social,
        texto="Con imagen",
        adjunto=SimpleUploadedFile("post.png", TINY_PNG, content_type="image/png"),
    )
    assert post.adjunto.name.startswith(f"org_{org_a.id}/social/")

    saved_atts, rejected, _ = _save_email_attachments(
        [ParsedEmailAttachment(filename="doc.pdf", content_type="application/pdf", data=b"%PDF-1.4\n...")],
        organizacion_id=org_a.id,
    )
    assert not rejected
    assert saved_atts[0]["path"].startswith(f"org_{org_a.id}/inbox/attachments/email/")

    # 2. Adjunto privado de inbox: guardado bajo org_<id>/inbox/attachments/ y servido solo con autorización
    ch_web = Channel.objects.create(
        organizacion=org_a, nombre="Web Media", tipo=Channel.TipoCanal.WEBCHAT
    )
    conv_a = Conversation.objects.create(
        organizacion=org_a, canal=ch_web, contacto_external_id="vis_media"
    )
    r_msg = ca.post(
        f"/api/inbox/conversaciones/{conv_a.id}/mensajes/",
        {
            "tipo": "image",
            "contenido": "Foto privada",
            "archivo": SimpleUploadedFile("privado.png", TINY_PNG, content_type="image/png"),
        },
        format="multipart",
    )
    assert r_msg.status_code == 201
    msg = Message.objects.get(pk=r_msg.data["id"])
    assert msg.archivo.name.startswith(f"org_{org_a.id}/inbox/attachments/")
    archivo_url = r_msg.data["archivo_url"]
    assert f"/api/inbox/adjuntos/{msg.id}/?sig=" in archivo_url

    # Org A autenticado accede OK
    assert ca.get(f"/api/inbox/adjuntos/{msg.id}/").status_code == 200
    # URL firmada sin sesión (ej. <img src>) accede OK
    anon = _client()
    rel_signed = archivo_url.split("/api/inbox/adjuntos/", 1)[1]
    assert anon.get(f"/api/inbox/adjuntos/{rel_signed}").status_code == 200

    # Org B autenticado -> 404 (ni siquiera con la URL firmada de A)
    assert cb.get(f"/api/inbox/adjuntos/{msg.id}/").status_code == 404
    assert cb.get(f"/api/inbox/adjuntos/{rel_signed}").status_code == 404

    # Anónimo sin firma -> 401; firma manipulada -> 403
    assert anon.get(f"/api/inbox/adjuntos/{msg.id}/").status_code == 401
    assert anon.get(f"/api/inbox/adjuntos/{msg.id}/?sig=firma-falsa").status_code == 403

    # Acceso directo por /media/... a adjuntos privados de inbox -> bloqueado (403 en DEBUG, 404 en prod)
    from config.urls import _serve_public_media

    rf = RequestFactory()
    direct_resp = _serve_public_media(rf.get(f"/media/{msg.archivo.name}"), msg.archivo.name)
    assert direct_resp.status_code == 403
    # En cambio, activos públicos de branding sí pueden servirse en DEBUG
    pub_resp = _serve_public_media(rf.get(f"/media/{org_a.logo_claro.name}"), org_a.logo_claro.name)
    assert pub_resp.status_code == 200
    pub_resp.close()


@pytest.mark.django_db
def test_procrastinate_tasks_skip_suspended_organizations(two_orgs, settings):
    settings.FLOWS_SYNC = True
    org_a = two_orgs["org_a"]

    ch_wa = Channel.objects.create(
        organizacion=org_a, nombre="WA Task", tipo=Channel.TipoCanal.WHATSAPP_CLOUD, external_id="wa_task_1"
    )
    ch_mail = Channel.objects.create(
        organizacion=org_a, nombre="Mail Task", tipo=Channel.TipoCanal.EMAIL, external_id="task@orga.org"
    )
    acc_mail = EmailAccount.objects.create(
        organizacion=org_a, canal=ch_mail, direccion_correo="task@orga.org"
    )
    contact_a = Contact.objects.create(
        organizacion=org_a, nombre="Dest", telefono="50370001234", whatsapp_id="50370001234"
    )
    camp = Campaign.objects.create(
        organizacion=org_a,
        nombre="Camp Susp",
        canal=ch_wa,
        mensaje="Hola",
        estado=Campaign.Estado.PROGRAMADA,
        programada_en=timezone.now() - timedelta(minutes=5),
    )
    seq = Sequence.objects.create(organizacion=org_a, nombre="Seq Susp", canal=ch_wa, activa=True)
    SequenceStep.objects.create(secuencia=seq, orden=1, espera_horas=0, mensaje="Paso 1")
    ins = camp_services.inscribir(seq, contact_a)
    ins.proximo_envio_en = timezone.now() - timedelta(minutes=5)
    ins.save(update_fields=["proximo_envio_en"])

    flow = Flow.objects.create(organizacion=org_a, nombre="Flow Susp", activo=True)
    fv = FlowVersion.objects.create(
        flow=flow,
        numero=1,
        grafo={
            "nodes": [
                {"id": "t", "type": "trigger", "data": {"tipo": "mensaje_entrante"}},
                {"id": "e", "type": "etiqueta", "data": {"etiqueta": "no_debe_correr"}},
            ],
            "edges": [{"id": "e1", "source": "t", "target": "e"}],
        },
        estado=FlowVersion.Estado.PUBLICADA,
    )
    flow.version_activa = fv
    flow.save(update_fields=["version_activa"])
    run = flow_engine.nuevo_run(fv, contacto_id=contact_a.id)

    ch_ig = Channel.objects.create(
        organizacion=org_a, nombre="IG Task", tipo=Channel.TipoCanal.INSTAGRAM, external_id="ig_task_1"
    )
    CommentRule.objects.create(
        organizacion=org_a,
        nombre="AutoResp",
        accion=CommentRule.Accion.RESPONDER,
        respuesta_texto="Gracias",
    )
    cmt = Comment.objects.create(
        organizacion=org_a, canal=ch_ig, external_id="cmt_susp_1", texto="Hola"
    )
    post = ScheduledPost.objects.create(
        organizacion=org_a,
        canal=ch_ig,
        texto="Post vencido",
        estado=ScheduledPost.Estado.PROGRAMADA,
        programada_en=timezone.now() - timedelta(minutes=5),
    )

    # Suspender organización A
    org_a.estado = Organization.Estado.SUSPENDIDA
    org_a.save(update_fields=["estado"])

    # 1. Reportes semanales IA -> 0 reportes para org suspendida
    assert ai_reports.generar_semanal() == 0
    assert AIReport.objects.filter(organizacion=org_a).count() == 0

    # 2. Flows task -> no avanza ni etiqueta
    ejecutar_run_task(run.id)
    run.refresh_from_db()
    assert run.estado == FlowRun.Estado.EN_CURSO
    assert contact_a.etiquetas.count() == 0
    assert flow_engine.procesar_evento(org_a, {"tipo": "mensaje", "texto": "hola"}) is None

    # 3. Correo tasks -> rechaza / procesa 0
    assert sincronizar_cuenta_correo_task(acc_mail.id)["ok"] is False
    assert sincronizar_cuentas_correo_task(0)["processed"] == 0

    # 4. Campañas y secuencias -> 0 lanzadas, 0 enviadas
    assert camp_services.lanzar_programadas() == 0
    camp.estado = Campaign.Estado.EN_CURSO
    camp.save(update_fields=["estado"])
    camp_services.preparar_campana(camp)
    assert camp_services.procesar_lote(camp.id) is False
    assert camp_services.procesar_secuencias() == 0

    # 5. Social -> no aplica reglas ni publica posts vencidos
    social_services.aplicar_reglas(cmt.id)
    cmt.refresh_from_db()
    assert cmt.regla_id is None
    assert social_services.publicar_vencidas() == 0
    post.refresh_from_db()
    assert post.estado == ScheduledPost.Estado.PROGRAMADA
