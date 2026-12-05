import json
from datetime import timedelta
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.channels.models import Channel
from apps.contacts.models import (
    AlliedOrganization,
    Contact,
    ContactTag,
    CustomFieldDefinition,
    HabeasDataRecord,
    HabeasDataRequest,
)
from apps.core.models import Department, Organization, Role, SecurityAuditLog, User
from apps.crm.models import ActivityType, Board, BoardStage, Case, CaseActivity
from apps.inbox.models import Conversation, Message


@pytest.fixture
def contacts_env(db):
    call_command("seed_permisos")
    org = Organization.objects.first()
    admin_role = Role.objects.get(organizacion=org, nombre="Administrador")
    asesor_role = Role.objects.get(organizacion=org, nombre="Asesor de Atención")
    dir_role = Role.objects.get(organizacion=org, nombre="Dirección Ejecutiva")

    admin = User.objects.create_user(
        email="admin.contacts@ong.org",
        password="SuperPassword2026!",
        nombre_completo="Admin Contactos",
        organizacion=org,
        rol=admin_role,
    )
    asesor = User.objects.create_user(
        email="asesor.contacts@ong.org",
        password="AsesorPassword2026!",
        nombre_completo="Asesor Contactos",
        organizacion=org,
        rol=asesor_role,
    )
    directora = User.objects.create_user(
        email="dir.contacts@ong.org",
        password="DirPassword2026!",
        nombre_completo="Directora Ejecutiva",
        organizacion=org,
        rol=dir_role,
    )
    return {
        "org": org,
        "admin": admin,
        "asesor": asesor,
        "directora": directora,
    }


def _client(user: User) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=user)
    return c


@pytest.mark.django_db
def test_rbac_and_tenant_isolation_contacts(contacts_env):
    dir_client = _client(contacts_env["directora"])
    asesor_client = _client(contacts_env["asesor"])

    # Dirección Ejecutiva puede ver pero no crear ni exportar
    assert dir_client.get("/api/contacts/contactos/").status_code == 200
    assert (
        dir_client.post("/api/contacts/contactos/", {"nombre": "Bloqueado"}, format="json").status_code
        == 403
    )
    assert dir_client.get("/api/contacts/contactos/exportar/").status_code == 403

    # Asesor puede crear pero no eliminar
    created = asesor_client.post(
        "/api/contacts/contactos/",
        {"nombre": "Lucía", "apellido": "Méndez", "telefono": "+503 7123 4567"},
        format="json",
    )
    assert created.status_code == 201
    cid = created.data["id"]
    assert asesor_client.delete(f"/api/contacts/contactos/{cid}/").status_code == 403

    # Aislamiento multi-organización
    other_org = Organization.objects.create(nombre="ONG Ajena", nombre_corto="Ajena")
    foreign_contact = Contact.objects.create(organizacion=other_org, nombre="Externo")
    assert asesor_client.get(f"/api/contacts/contactos/{foreign_contact.id}/").status_code == 404


@pytest.mark.django_db
def test_dynamic_fields_allied_org_tags_and_validation(contacts_env):
    client = _client(contacts_env["admin"])

    # Definir campos dinámicos en BD
    r_def1 = client.post(
        "/api/contacts/campos-dinamicos/",
        {
            "entidad": "contacto",
            "clave": "programa_interes",
            "etiqueta": "Programa de Interés",
            "tipo": "seleccion",
            "opciones": ["Educación", "Salud", "Voluntariado"],
            "requerido": True,
            "orden": 1,
        },
        format="json",
    )
    assert r_def1.status_code == 201

    r_def2 = client.post(
        "/api/contacts/campos-dinamicos/",
        {
            "entidad": "contacto",
            "clave": "fecha_ingreso",
            "etiqueta": "Fecha de Ingreso",
            "tipo": "fecha",
            "requerido": False,
            "orden": 2,
        },
        format="json",
    )
    assert r_def2.status_code == 201

    # Crear organización aliada y etiqueta
    org_aliada = client.post(
        "/api/contacts/organizaciones-aliadas/",
        {"nombre": "Fundación Futuro", "siglas": "FF", "tipo": "educativa", "ciudad": "San Salvador"},
        format="json",
    )
    assert org_aliada.status_code == 201
    tag = client.post(
        "/api/contacts/etiquetas/",
        {"nombre": "Becario", "color": "#2563eb"},
        format="json",
    )
    assert tag.status_code == 201

    # Falta campo requerido -> 400
    bad_req = client.post(
        "/api/contacts/contactos/",
        {"nombre": "Carlos", "correo": "carlos@ejemplo.org"},
        format="json",
    )
    assert bad_req.status_code == 400

    # Opción inválida o clave desconocida -> 400
    bad_opt = client.post(
        "/api/contacts/contactos/",
        {
            "nombre": "Carlos",
            "campos_dinamicos": {"programa_interes": "Invalido"},
        },
        format="json",
    )
    assert bad_opt.status_code == 400

    bad_key = client.post(
        "/api/contacts/contactos/",
        {
            "nombre": "Carlos",
            "campos_dinamicos": {"programa_interes": "Educación", "no_existe": "x"},
        },
        format="json",
    )
    assert bad_key.status_code == 400

    # Creación válida aceptando fecha dd/mm/yyyy en campo dinámico
    ok = client.post(
        "/api/contacts/contactos/",
        {
            "nombre": "Carlos",
            "apellido": "Rivas",
            "correo": "Carlos@Ejemplo.org",
            "telefono": "+503 7000 1111",
            "organizacion_aliada": org_aliada.data["id"],
            "etiquetas_ids": [tag.data["id"]],
            "campos_dinamicos": {
                "programa_interes": "Educación",
                "fecha_ingreso": "15/03/2026",
            },
        },
        format="json",
    )
    assert ok.status_code == 201
    assert ok.data["correo"] == "carlos@ejemplo.org"
    assert ok.data["campos_dinamicos"]["fecha_ingreso"] == "2026-03-15"
    assert ok.data["organizacion_aliada_nombre"] == "Fundación Futuro"
    assert len(ok.data["etiquetas_detalle"]) == 1


@pytest.mark.django_db
def test_habeas_data_opt_in_opt_out_history_and_360(contacts_env):
    client = _client(contacts_env["admin"])
    org = contacts_env["org"]
    dep = Department.objects.filter(organizacion=org).first()

    c_res = client.post(
        "/api/contacts/contactos/",
        {"nombre": "Elena", "apellido": "Torres", "telefono": "+503 7222 3333"},
        format="json",
    )
    assert c_res.status_code == 201
    cid = c_res.data["id"]
    assert c_res.data["habeas_data_estado"] == "pendiente"

    # Opt-in
    r_in = client.post(
        f"/api/contacts/contactos/{cid}/habeas-data/",
        {
            "estado": "opt_in",
            "canal": "whatsapp",
            "fuente": "Mensaje bienvenida",
            "evidencia": "Aceptó política de datos",
        },
        format="json",
    )
    assert r_in.status_code == 201

    # Opt-out
    r_out = client.post(
        f"/api/contacts/contactos/{cid}/habeas-data/",
        {
            "estado": "opt_out",
            "canal": "webchat",
            "fuente": "Formulario baja",
            "evidencia": "Solicitó dejar de recibir mensajes",
        },
        format="json",
    )
    assert r_out.status_code == 201

    hist = client.get(f"/api/contacts/contactos/{cid}/habeas-data/")
    assert hist.status_code == 200
    assert len(hist.data) == 2
    assert hist.data[0]["estado"] == "opt_out"
    assert hist.data[1]["estado"] == "opt_in"
    assert SecurityAuditLog.objects.filter(evento="HABEAS_DATA_UPDATED").count() == 2

    # Crear caso y actividad en CRM para verificar Vista 360
    contact = Contact.objects.get(id=cid)
    board = Board.objects.create(organizacion=org, nombre="Seguimiento")
    stage = BoardStage.objects.create(tablero=board, nombre="Nuevo", orden=0, es_inicial=True)
    act_type = ActivityType.objects.create(organizacion=org, nombre="Llamada")
    caso = Case.objects.create(
        organizacion=org,
        titulo="Solicitud de apoyo",
        tablero=board,
        etapa=stage,
        contacto=contact,
        departamento=dep,
    )
    from django.utils import timezone

    CaseActivity.objects.create(
        organizacion=org,
        caso=caso,
        tipo=act_type,
        resumen="Llamar para confirmar",
        fecha_vencimiento=timezone.localdate(),
    )

    vista_360 = client.get(f"/api/contacts/contactos/{cid}/360/")
    assert vista_360.status_code == 200
    assert vista_360.data["contacto"]["habeas_data_estado"] == "opt_out"
    assert len(vista_360.data["historial_habeas_data"]) == 2
    assert vista_360.data["metricas"]["total_casos"] == 1
    assert vista_360.data["metricas"]["actividades_hoy"] == 1

    # Archivar y restaurar
    assert client.delete(f"/api/contacts/contactos/{cid}/").status_code == 204
    assert client.get(f"/api/contacts/contactos/{cid}/").status_code == 404
    assert client.post(f"/api/contacts/contactos/{cid}/restaurar/").status_code == 200
    assert client.get(f"/api/contacts/contactos/{cid}/").status_code == 200


@pytest.mark.django_db
def test_import_and_export_excel_and_csv(contacts_env):
    client = _client(contacts_env["admin"])
    CustomFieldDefinition.objects.create(
        organizacion=contacts_env["org"],
        entidad="contacto",
        clave="comunidad",
        etiqueta="Comunidad",
        tipo="texto",
    )

    # Descargar plantilla xlsx
    tpl = client.get("/api/contacts/contactos/plantilla-importacion/?formato=xlsx")
    assert tpl.status_code == 200
    assert "spreadsheetml" in tpl["Content-Type"]

    # Importar CSV con campo dinámico, etiqueta, organización aliada y habeas data
    csv_content = (
        "nombre,apellido,correo,telefono,organizacion_aliada,etiquetas,habeas_data_estado,comunidad\n"
        "Sofía,Castro,sofia@ong.org,+503 7333 4444,Cruz Verde,\"salud, lider\",opt_in,Zona Norte\n"
        ",SinNombre,bad@ong.org,,,,,\n"
    ).encode()
    csv_file = SimpleUploadedFile("import.csv", csv_content, content_type="text/csv")
    imp = client.post(
        "/api/contacts/contactos/importar/",
        {"archivo": csv_file, "actualizar_existentes": True},
        format="multipart",
    )
    assert imp.status_code == 200
    assert imp.data["creados"] == 1
    assert len(imp.data["errores"]) == 1

    sofia = Contact.objects.get(correo="sofia@ong.org")
    assert sofia.organizacion_aliada.nombre == "Cruz Verde"
    assert sofia.campos_dinamicos["comunidad"] == "Zona Norte"
    assert sofia.habeas_data_estado == "opt_in"
    assert HabeasDataRecord.objects.filter(contacto=sofia, estado="opt_in").exists()
    assert ContactTag.objects.filter(nombre="lider").exists()
    assert AlliedOrganization.objects.filter(nombre="Cruz Verde").exists()

    # Exportar XLSX y verificar contenido legible con openpyxl y fechas dd/mm/yyyy
    exp_xlsx = client.get("/api/contacts/contactos/exportar/?formato=xlsx")
    assert exp_xlsx.status_code == 200
    wb = load_workbook(BytesIO(exp_xlsx.content))
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert "Comunidad" in rows[0]
    assert rows[1][0] == "Sofía"
    # Fecha de habeas data en formato dd/mm/yyyy HH:mm
    hd_date_idx = rows[0].index("Fecha Habeas Data")
    assert "/" in str(rows[1][hd_date_idx])

    # Exportar CSV
    exp_csv = client.get("/api/contacts/contactos/exportar/?formato=csv")
    assert exp_csv.status_code == 200
    assert "Sofía" in exp_csv.content.decode("utf-8-sig")

    # Re-importar el XLSX exportado actualizando existente
    xlsx_upload = SimpleUploadedFile(
        "reimport.xlsx",
        exp_xlsx.content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    reimp = client.post(
        "/api/contacts/contactos/importar/",
        {"archivo": xlsx_upload, "actualizar_existentes": True},
        format="multipart",
    )
    assert reimp.status_code == 200
    assert reimp.data["actualizados"] == 1


@pytest.mark.django_db
def test_habeas_data_requests_export_anonymize_delete_and_audit(contacts_env):
    admin_client = _client(contacts_env["admin"])
    asesor_client = _client(contacts_env["asesor"])
    org = contacts_env["org"]

    # RBAC: Asesor no tiene permiso contactos:habeas_data:ver ni gestionar
    assert asesor_client.get("/api/contacts/solicitudes-habeas-data/").status_code == 403
    assert (
        asesor_client.post(
            "/api/contacts/solicitudes-habeas-data/",
            {"contacto": 1, "tipo": "exportar"},
            format="json",
        ).status_code
        == 403
    )

    # Crear contacto + consentimiento + conversación en inbox + caso en CRM
    contact = Contact.objects.create(
        organizacion=org,
        nombre="Mateo",
        apellido="Vargas",
        correo="mateo.vargas@ejemplo.org",
        telefono="+503 7555 1234",
        whatsapp_id="50375551234",
        habeas_data_estado=Contact.HabeasDataEstado.OPT_IN,
        habeas_data_fecha=timezone.now(),
        habeas_data_canal="whatsapp",
    )
    HabeasDataRecord.objects.create(
        organizacion=org,
        contacto=contact,
        estado=Contact.HabeasDataEstado.OPT_IN,
        canal="whatsapp",
        fuente="Bienvenida",
        evidencia="Aceptó tratamiento",
        registrado_por=contacts_env["admin"],
    )

    channel = Channel.objects.create(
        organizacion=org,
        nombre="WhatsApp ONG",
        tipo=Channel.TipoCanal.WHATSAPP_QR,
    )
    conv = Conversation.objects.create(
        organizacion=org,
        canal=channel,
        contacto_external_id="50375551234",
        contacto_nombre="Mateo Vargas",
        contacto_telefono="+503 7555 1234",
        contacto_id_ref=contact.id,
        estado=Conversation.Estado.ABIERTA,
    )
    Message.objects.create(
        organizacion=org,
        conversacion=conv,
        direccion=Message.Direccion.ENTRANTE,
        contenido="Hola, necesito información de becas.",
    )

    board = Board.objects.create(organizacion=org, nombre="Becas")
    stage = BoardStage.objects.create(tablero=board, nombre="Ingreso", orden=0, es_inicial=True)
    case = Case.objects.create(
        organizacion=org,
        titulo="Beca Universitaria",
        tablero=board,
        etapa=stage,
        contacto=contact,
    )

    # 1) Solicitud de EXPORTACIÓN (aprobación + descarga JSON y CSV)
    req_exp = admin_client.post(
        "/api/contacts/solicitudes-habeas-data/",
        {
            "contacto": contact.id,
            "tipo": "exportar",
            "canal_solicitud": "correo",
            "solicitante_nombre": "Mateo Vargas",
            "solicitante_identificacion": "DUI-001",
            "motivo": "Portabilidad de datos personales",
            "formato_exportacion": "json",
            "fecha_limite": (timezone.localdate() + timedelta(days=10)).strftime("%d/%m/%Y"),
        },
        format="json",
    )
    assert req_exp.status_code == 201
    exp_id = req_exp.data["id"]
    assert req_exp.data["codigo"].startswith("HD-")
    assert req_exp.data["estado"] == "pendiente"
    assert req_exp.data["semaforo_plazo"] == "en_tiempo"
    assert SecurityAuditLog.objects.filter(evento="HABEAS_DATA_REQUEST_CREATED").exists()

    # No se puede ejecutar antes de aprobar
    assert (
        admin_client.post(f"/api/contacts/solicitudes-habeas-data/{exp_id}/ejecutar/").status_code
        == 400
    )

    # Aprobar
    appr = admin_client.post(
        f"/api/contacts/solicitudes-habeas-data/{exp_id}/aprobar/",
        {"decision_nota": "Identidad verificada"},
        format="json",
    )
    assert appr.status_code == 200
    assert appr.data["estado"] == "aprobada"
    assert SecurityAuditLog.objects.filter(evento="HABEAS_DATA_REQUEST_APPROVED").exists()

    # Descargar JSON (incluye contacto, consentimientos, conversaciones via interfaz perezosa y casos)
    dl_json = admin_client.get(f"/api/contacts/solicitudes-habeas-data/{exp_id}/descargar/?formato=json")
    assert dl_json.status_code == 200
    bundle = json.loads(dl_json.content.decode("utf-8"))
    assert bundle["contacto"]["correo"] == "mateo.vargas@ejemplo.org"
    assert len(bundle["consentimientos"]) == 1
    assert len(bundle["conversaciones"]) == 1
    assert bundle["conversaciones"][0]["mensajes"][0]["contenido"].startswith("Hola, necesito")
    assert len(bundle["casos_crm"]) == 1

    # Descargar CSV con fechas dd/mm/yyyy
    dl_csv = admin_client.get(f"/api/contacts/solicitudes-habeas-data/{exp_id}/descargar/?formato=csv")
    assert dl_csv.status_code == 200
    csv_text = dl_csv.content.decode("utf-8-sig")
    assert "CONVERSACION" in csv_text
    assert "MENSAJE" in csv_text
    assert "Mateo Vargas" in csv_text
    assert SecurityAuditLog.objects.filter(evento="HABEAS_DATA_EXPORTED").count() >= 2

    # Verificar Ficha 360 incluye solicitudes_habeas_data
    v360 = admin_client.get(f"/api/contacts/contactos/{contact.id}/360/")
    assert v360.status_code == 200
    assert len(v360.data["solicitudes_habeas_data"]) == 1

    # 2) Solicitud rechazada (valida nota obligatoria) y resumen con vencidas
    req_rej = admin_client.post(
        "/api/contacts/solicitudes-habeas-data/",
        {"contacto": contact.id, "tipo": "eliminar", "plazo_dias": 5},
        format="json",
    )
    assert req_rej.status_code == 201
    rej_id = req_rej.data["id"]
    assert (
        admin_client.post(
            f"/api/contacts/solicitudes-habeas-data/{rej_id}/rechazar/",
            {"decision_nota": ""},
            format="json",
        ).status_code
        == 400
    )
    rej_ok = admin_client.post(
        f"/api/contacts/solicitudes-habeas-data/{rej_id}/rechazar/",
        {"decision_nota": "Falta documento de identidad"},
        format="json",
    )
    assert rej_ok.status_code == 200
    assert rej_ok.data["estado"] == "rechazada"
    assert SecurityAuditLog.objects.filter(evento="HABEAS_DATA_REQUEST_REJECTED").exists()

    # 3) Solicitud de ANONIMIZACIÓN
    req_anon = admin_client.post(
        "/api/contacts/solicitudes-habeas-data/",
        {
            "contacto": contact.id,
            "tipo": "anonimizar",
            "motivo": "Solicitud de olvido conservando estadística de caso",
        },
        format="json",
    )
    assert req_anon.status_code == 201
    anon_id = req_anon.data["id"]
    exec_anon = admin_client.post(
        f"/api/contacts/solicitudes-habeas-data/{anon_id}/aprobar/",
        {"decision_nota": "Aprobada y ejecutada", "ejecutar_ahora": True},
        format="json",
    )
    assert exec_anon.status_code == 200
    assert exec_anon.data["estado"] == "completada"

    contact.refresh_from_db()
    conv.refresh_from_db()
    case.refresh_from_db()
    assert contact.correo == ""
    assert contact.telefono == ""
    assert contact.activo is False
    assert contact.habeas_data_estado == Contact.HabeasDataEstado.OPT_OUT
    assert "Anonimizado" in contact.nombre_completo
    assert "Anonimizado" in conv.contacto_nombre
    assert conv.contacto_telefono == ""
    assert case.contacto_id == contact.id
    assert SecurityAuditLog.objects.filter(evento="HABEAS_DATA_ANONYMIZED").exists()

    # 4) Solicitud de ELIMINACIÓN definitiva (aun con casos protegidos y conversaciones)
    req_del = admin_client.post(
        "/api/contacts/solicitudes-habeas-data/",
        {"contacto": contact.id, "tipo": "eliminar", "motivo": "Supresión total"},
        format="json",
    )
    assert req_del.status_code == 201
    del_id = req_del.data["id"]
    admin_client.post(
        f"/api/contacts/solicitudes-habeas-data/{del_id}/aprobar/",
        {"decision_nota": "Supresión aprobada"},
        format="json",
    )
    exec_del = admin_client.post(
        f"/api/contacts/solicitudes-habeas-data/{del_id}/ejecutar/",
        {},
        format="json",
    )
    assert exec_del.status_code == 200
    assert exec_del.data["estado"] == "completada"
    assert not Contact.objects.filter(id=contact.id).exists()
    assert not Conversation.objects.filter(id=conv.id).exists()
    assert not Case.objects.filter(id=case.id).exists()
    # El registro de solicitud sobrevive con contacto=None para trazabilidad legal
    del_obj = HabeasDataRequest.objects.get(id=del_id)
    assert del_obj.contacto is None
    assert "Contacto eliminado" in del_obj.contacto_resumen
    assert SecurityAuditLog.objects.filter(evento="HABEAS_DATA_DELETED").exists()

    # Resumen de bandeja
    resumen = admin_client.get("/api/contacts/solicitudes-habeas-data/resumen/")
    assert resumen.status_code == 200
    assert resumen.data["completadas"] == 3
    assert resumen.data["rechazadas"] == 1

    # Aislamiento multi-tenant
    other_org = Organization.objects.create(nombre="ONG Externa", nombre_corto="Ext")
    foreign_contact = Contact.objects.create(organizacion=other_org, nombre="Ajeno")
    foreign_req = HabeasDataRequest.objects.create(
        organizacion=other_org, contacto=foreign_contact, tipo="exportar"
    )
    assert (
        admin_client.get(f"/api/contacts/solicitudes-habeas-data/{foreign_req.id}/").status_code
        == 404
    )
