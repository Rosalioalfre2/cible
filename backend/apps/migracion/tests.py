import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.contacts.models import Contact
from apps.core.models import Organization, Role, User
from apps.crm.models import Board, BoardStage
from apps.inbox.models import ACDRule, QuickReply

CONTACTOS = "nombre,apellido,telefono,correo\nAna,Paz,70001111,ana@x.org\nLuis,Gil,70002222,luis@x.org\n,,,\n"
EMBUDOS = "embudo,etapa,orden,tipo_cierre\nVentas,Nuevo,1,\nVentas,Cerrado,2,ganado\n,Huérfana,1,\n"
REGLAS = (
    "tipo,nombre,contenido,estrategia,max_conversaciones\n"
    "respuesta_rapida,/hola,Hola!,,\nacd,General,,round_robin,5\nacd,Mala,,inexistente,\nraro,x,,,\n"
)


@pytest.fixture
def env(db):
    call_command("seed_permisos")
    org = Organization.objects.first()
    admin = User.objects.create_user(
        email="admin.mig@ong.org", password="SuperPassword2026!", nombre_completo="Admin",
        organizacion=org, rol=Role.objects.get(organizacion=org, nombre="Administrador"),
    )
    asesor = User.objects.create_user(
        email="asesor.mig@ong.org", password="AsesorPassword2026!", nombre_completo="Asesor",
        organizacion=org, rol=Role.objects.get(organizacion=org, nombre="Asesor de Atención"),
    )
    return org, admin, asesor


def _post(user, dry_run):
    c = APIClient()
    c.force_authenticate(user=user)
    f = lambda n, t: SimpleUploadedFile(n, t.encode(), content_type="text/csv")  # noqa: E731
    return c.post("/api/migracion/aumenta2/", {
        "contactos": f("c.csv", CONTACTOS), "embudos": f("e.csv", EMBUDOS),
        "reglas": f("r.csv", REGLAS), "dry_run": dry_run,
    }, format="multipart")


def test_dry_run_informa_y_no_persiste(env):
    org, admin, _ = env
    r = _post(admin, "true")
    assert r.status_code == 200, r.data
    assert r.data["dry_run"] is True
    assert r.data["contactos"]["creados"] == 2
    assert len(r.data["embudos"]["errores"]) == 1
    assert len(r.data["reglas"]["errores"]) == 2
    assert not Contact.objects.filter(organizacion=org).exists()
    assert not Board.objects.filter(organizacion=org, nombre="Ventas").exists()
    assert not QuickReply.objects.filter(organizacion=org).exists()


def test_aplicar_es_idempotente(env):
    org, admin, _ = env
    _post(admin, "false")
    r2 = _post(admin, "false")
    assert r2.data["contactos"]["creados"] == 0 and r2.data["contactos"]["actualizados"] == 2
    assert Contact.objects.filter(organizacion=org).count() == 2
    assert BoardStage.objects.filter(tablero__nombre="Ventas").count() == 2
    assert BoardStage.objects.get(tablero__nombre="Ventas", nombre="Nuevo").es_inicial
    assert BoardStage.objects.get(tablero__nombre="Ventas", nombre="Cerrado").es_cierre_exitoso
    assert QuickReply.objects.filter(organizacion=org, atajo="hola").count() == 1
    assert ACDRule.objects.get(organizacion=org, nombre="General").max_conversaciones_por_asesor == 5


def test_comando_dry_run_y_permisos(env, tmp_path, capsys):
    org, admin, asesor = env
    p = tmp_path / "e.csv"
    p.write_text(EMBUDOS)
    call_command("importar_aumenta2", org_id=org.id, usuario_email=admin.email, embudos=str(p))
    assert '"dry_run": true' in capsys.readouterr().out
    assert not Board.objects.filter(nombre="Ventas").exists()
    assert _post(asesor, "true").status_code == 403
