from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.contacts.models import Contact, ContactTag
from apps.core.models import Department, Organization, Role, SecurityAuditLog, User
from apps.crm.models import ActivityType, Board, Case, CaseDerivation, CaseNote


@pytest.fixture
def crm_env(db):
    call_command("seed_permisos")
    call_command("seed_crm_base")
    org = Organization.objects.first()
    admin_role = Role.objects.get(organizacion=org, nombre="Administrador")
    asesor_role = Role.objects.get(organizacion=org, nombre="Asesor de Atención")
    dir_role = Role.objects.get(organizacion=org, nombre="Dirección Ejecutiva")

    admin = User.objects.create_user(
        email="admin.crm@ong.org",
        password="SuperPassword2026!",
        nombre_completo="Admin CRM",
        organizacion=org,
        rol=admin_role,
    )
    asesor = User.objects.create_user(
        email="asesor.crm@ong.org",
        password="AsesorPassword2026!",
        nombre_completo="Asesor CRM",
        organizacion=org,
        rol=asesor_role,
    )
    directora = User.objects.create_user(
        email="dir.crm@ong.org",
        password="DirPassword2026!",
        nombre_completo="Directora CRM",
        organizacion=org,
        rol=dir_role,
    )
    contacto = Contact.objects.create(
        organizacion=org,
        nombre="Mateo",
        apellido="Gómez",
        telefono="+503 7555 6666",
    )
    board = Board.objects.filter(organizacion=org, es_predeterminado=True).first()
    stages = list(board.etapas.order_by("orden"))
    act_type = ActivityType.objects.filter(organizacion=org).first()
    deps = list(Department.objects.filter(organizacion=org).order_by("id"))

    return {
        "org": org,
        "admin": admin,
        "asesor": asesor,
        "directora": directora,
        "contacto": contacto,
        "board": board,
        "stages": stages,
        "act_type": act_type,
        "deps": deps,
    }


def _client(user: User) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=user)
    return c


@pytest.mark.django_db
def test_rbac_and_tenant_isolation_crm(crm_env):
    dir_client = _client(crm_env["directora"])
    asesor_client = _client(crm_env["asesor"])
    board = crm_env["board"]
    stage_ini = crm_env["stages"][0]

    # Dirección Ejecutiva puede consultar tableros y casos, pero no crear ni mover etapas
    assert dir_client.get("/api/crm/tableros/").status_code == 200
    assert dir_client.get(f"/api/crm/tableros/{board.id}/kanban/").status_code == 200
    assert (
        dir_client.post(
            "/api/crm/casos/",
            {
                "titulo": "No autorizado",
                "tablero": board.id,
                "etapa": stage_ini.id,
                "contacto": crm_env["contacto"].id,
            },
            format="json",
        ).status_code
        == 403
    )

    # Aislamiento multi-organización
    other_org = Organization.objects.create(nombre="Otra ONG CRM", nombre_corto="OtraCRM")
    other_board = Board.objects.create(organizacion=other_org, nombre="Ajeno")
    assert asesor_client.get(f"/api/crm/tableros/{other_board.id}/").status_code == 404


@pytest.mark.django_db
def test_boards_stages_kanban_lista_calendario_and_move_stage(crm_env):
    client = _client(crm_env["admin"])
    board = crm_env["board"]
    stages = crm_env["stages"]
    tag = ContactTag.objects.create(organizacion=crm_env["org"], nombre="Urgente", color="#ef4444")

    # Reordenar etapas
    reordered_ids = [s.id for s in reversed(stages)]
    r_reord = client.post(
        f"/api/crm/tableros/{board.id}/reordenar-etapas/",
        {"etapas_ids": reordered_ids},
        format="json",
    )
    assert r_reord.status_code == 200
    assert [s["id"] for s in r_reord.data] == reordered_ids
    # Restaurar orden original
    client.post(
        f"/api/crm/tableros/{board.id}/reordenar-etapas/",
        {"etapas_ids": [s.id for s in stages]},
        format="json",
    )

    # Crear caso con fecha límite para Calendario
    fecha_lim = (timezone.now() + timedelta(days=2)).isoformat()
    r_case = client.post(
        "/api/crm/casos/",
        {
            "titulo": "Orientación de beca",
            "descripcion": "Solicita información de becas comunitarias",
            "tablero": board.id,
            "etapa": stages[0].id,
            "contacto": crm_env["contacto"].id,
            "departamento": crm_env["deps"][0].id,
            "asignado_a": crm_env["asesor"].id,
            "prioridad": "alta",
            "fecha_limite": fecha_lim,
            "etiquetas_ids": [tag.id],
        },
        format="json",
    )
    assert r_case.status_code == 201
    case_id = r_case.data["id"]
    assert r_case.data["codigo"].startswith("CASO-")

    # Vista Kanban
    kanban = client.get(f"/api/crm/tableros/{board.id}/kanban/")
    assert kanban.status_code == 200
    assert len(kanban.data["columnas"]) == len(stages)
    assert kanban.data["columnas"][0]["total_casos"] == 1

    # No se puede eliminar etapa o tablero con casos
    assert client.delete(f"/api/crm/etapas/{stages[0].id}/").status_code == 400
    assert client.delete(f"/api/crm/tableros/{board.id}/").status_code == 400

    # Mover a etapa de cierre exitoso -> establece cerrado_en
    cierre_stage = next(s for s in stages if s.es_cierre_exitoso)
    moved = client.post(
        f"/api/crm/casos/{case_id}/mover-etapa/",
        {"etapa_id": cierre_stage.id, "posicion": 1, "nota": "Caso resuelto con éxito"},
        format="json",
    )
    assert moved.status_code == 200
    assert moved.data["etapa"] == cierre_stage.id
    assert moved.data["cerrado_en"] is not None
    assert SecurityAuditLog.objects.filter(evento="CASE_STAGE_CHANGED").exists()

    # Reabrir caso moviendo a etapa intermedia -> limpia cerrado_en
    reopened = client.post(
        f"/api/crm/casos/{case_id}/mover-etapa/",
        {"etapa_id": stages[1].id},
        format="json",
    )
    assert reopened.status_code == 200
    assert reopened.data["cerrado_en"] is None

    # Vista Calendario
    desde = (timezone.localdate() - timedelta(days=1)).strftime("%d/%m/%Y")
    hasta = (timezone.localdate() + timedelta(days=10)).strftime("%d/%m/%Y")
    cal = client.get(f"/api/crm/casos/calendario/?desde={desde}&hasta={hasta}")
    assert cal.status_code == 200
    assert any(ev["caso_id"] == case_id and ev["tipo_evento"] == "caso_limite" for ev in cal.data)


@pytest.mark.django_db
def test_activities_semaphore_derivation_and_chatter(crm_env):
    client = _client(crm_env["asesor"])
    board = crm_env["board"]
    stage_ini = crm_env["stages"][0]
    act_type = crm_env["act_type"]
    dep_origen, dep_destino = crm_env["deps"][0], crm_env["deps"][1]

    case = Case.objects.create(
        organizacion=crm_env["org"],
        titulo="Caso con actividades y derivación",
        tablero=board,
        etapa=stage_ini,
        contacto=crm_env["contacto"],
        departamento=dep_origen,
        asignado_a=crm_env["asesor"],
        creado_por=crm_env["asesor"],
    )

    hoy = timezone.localdate()
    ayer = hoy - timedelta(days=1)
    manana = hoy + timedelta(days=2)

    # Crear actividades: vencida, hoy, futura
    r_vencida = client.post(
        f"/api/crm/casos/{case.id}/actividades/",
        {
            "tipo": act_type.id,
            "resumen": "Llamada atrasada",
            "fecha_vencimiento": ayer.isoformat(),
        },
        format="json",
    )
    assert r_vencida.status_code == 201
    assert r_vencida.data["semaforo"] == "vencida"

    r_hoy = client.post(
        f"/api/crm/casos/{case.id}/actividades/",
        {
            "tipo": act_type.id,
            "resumen": "Seguimiento hoy",
            "fecha_vencimiento": hoy.isoformat(),
        },
        format="json",
    )
    assert r_hoy.status_code == 201
    assert r_hoy.data["semaforo"] == "hoy"

    r_futura = client.post(
        f"/api/crm/casos/{case.id}/actividades/",
        {
            "tipo": act_type.id,
            "resumen": "Revisión futura",
            "fecha_vencimiento": manana.isoformat(),
        },
        format="json",
    )
    assert r_futura.status_code == 201
    assert r_futura.data["semaforo"] == "futura"

    # Resumen semáforo y semáforo agregado en el caso (prioriza vencida)
    resumen = client.get("/api/crm/actividades/resumen-semaforo/?asignado_a=me")
    assert resumen.status_code == 200
    assert resumen.data == {"vencidas": 1, "hoy": 1, "futuras": 1, "total_pendientes": 3}

    case_detail = client.get(f"/api/crm/casos/{case.id}/")
    assert case_detail.data["semaforo_actividad"] == "vencida"

    # Filtrar casos por semáforo
    assert client.get("/api/crm/casos/?semaforo=vencida").data["count"] == 1
    assert client.get("/api/crm/casos/?semaforo=hoy").data["count"] == 0

    # Completar la vencida -> el caso pasa a semáforo 'hoy'
    comp = client.post(
        f"/api/crm/actividades/{r_vencida.data['id']}/completar/",
        {"resultado": "Se contactó al ciudadano"},
        format="json",
    )
    assert comp.status_code == 200
    assert comp.data["estado"] == "completada"
    assert client.get(f"/api/crm/casos/{case.id}/").data["semaforo_actividad"] == "hoy"

    # Nota con mención
    r_nota = client.post(
        f"/api/crm/casos/{case.id}/notas/",
        {
            "tipo": "nota",
            "cuerpo": "Por favor revisar documentación @Admin",
            "menciones_ids": [crm_env["admin"].id],
        },
        format="json",
    )
    assert r_nota.status_code == 201
    assert r_nota.data["menciones_detalle"][0]["id"] == crm_env["admin"].id

    # Derivación entre áreas
    r_deriv = client.post(
        f"/api/crm/casos/{case.id}/derivar/",
        {
            "departamento_destino": dep_destino.id,
            "usuario_destino": crm_env["admin"].id,
            "motivo": "Requiere seguimiento del área comunitaria",
        },
        format="json",
    )
    assert r_deriv.status_code == 201
    assert CaseDerivation.objects.filter(caso=case, departamento_destino=dep_destino).exists()
    assert CaseNote.objects.filter(caso=case, tipo=CaseNote.Tipo.SISTEMA).exists()
    assert SecurityAuditLog.objects.filter(evento="CASE_DERIVED").exists()

    case.refresh_from_db()
    assert case.departamento_id == dep_destino.id
    assert case.asignado_a_id == crm_env["admin"].id

    # Chatter unificado: notas + cambios de django-simple-history + derivaciones + actividades
    chatter = client.get(f"/api/crm/casos/{case.id}/chatter/")
    assert chatter.status_code == 200
    categorias = {item["categoria"] for item in chatter.data}
    assert {"nota", "cambio", "derivacion", "actividad"}.issubset(categorias)

    # Filtro de chatter por categoría
    chatter_deriv = client.get(f"/api/crm/casos/{case.id}/chatter/?categoria=derivacion")
    assert chatter_deriv.status_code == 200
    assert len(chatter_deriv.data) == 1
    assert dep_destino.nombre in chatter_deriv.data[0]["titulo"]
