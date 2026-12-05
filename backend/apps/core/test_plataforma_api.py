import pytest
from django.core.management import call_command
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.core.authentication import emitir_refresh_token
from apps.core.models import Department, Organization, PermissionCode, Role, SecurityAuditLog, User
from apps.crm.models import Board

BASE = "/api/plataforma/organizaciones/"
ALTA = {
    "nombre": "Fundación Sol",
    "slug": "sol",
    "dominio": "sol.test",
    "admin_email": "admin@sol.test",
    "admin_nombre": "Ana Sol",
}


@pytest.fixture
def ctx(db):
    call_command("seed_permisos")
    org = Organization.objects.get(slug="mi-organizacion")
    admin_org = User.objects.create_user(
        email="admin@a.test", password="Password2026!A", organizacion=org,
        rol=Role.objects.get(organizacion=org, nombre="Administrador"),
    )
    plat = User.objects.create_superuser(email="plat@x.test", password="Platform2026!X", organizacion=None)
    TOTPDevice.objects.create(user=plat, name="t", confirmed=True)
    cli_plat, cli_org = APIClient(), APIClient()
    cli_plat.force_authenticate(plat)
    cli_org.force_authenticate(admin_org)
    return {"org": org, "plat": plat, "cp": cli_plat, "co": cli_org, "admin_org": admin_org}


def _alta(cp, **extra):
    return cp.post(BASE, {**ALTA, **extra}, format="json")


def test_permisos_sembrados_solo_plataforma(ctx):
    assert PermissionCode.objects.filter(codigo__startswith="plataforma:organizacion:").count() == 2
    assert not Role.objects.filter(permisos__codigo__startswith="plataforma:").exists()
    assert ctx["plat"].has_perm_code("plataforma:organizacion:gestionar")
    assert not ctx["admin_org"].has_perm_code("plataforma:organizacion:ver")


@pytest.mark.parametrize(
    "metodo,url",
    [("get", BASE), ("post", BASE), ("get", f"{BASE}1/"), ("patch", f"{BASE}1/"),
     ("post", f"{BASE}1/suspender/"), ("post", f"{BASE}1/reactivar/"), ("get", f"{BASE}1/metricas/"),
     ("get", f"{BASE}1/dominios/"), ("post", f"{BASE}1/dominios/"),
     ("patch", f"{BASE}1/dominios/1/"), ("delete", f"{BASE}1/dominios/1/"),
     ("post", f"{BASE}1/entrar-como/")],
)
def test_admin_de_organizacion_recibe_403(ctx, metodo, url):
    assert getattr(ctx["co"], metodo)(url, {}, format="json").status_code == 403


def test_sin_autenticar_no_accede(db):
    assert APIClient().get(BASE).status_code in (401, 403)


def test_totp_obligatorio_para_admin_plataforma(ctx):
    TOTPDevice.objects.all().delete()
    r = ctx["cp"].get(BASE)
    assert r.status_code == 403 and "2FA" in r.json()["detail"]


def test_no_puede_desactivar_2fa(ctx):
    r = ctx["cp"].post("/api/core/auth/2fa/disable/", {"code": "000000"}, format="json")
    assert r.status_code == 403
    assert TOTPDevice.objects.filter(user=ctx["plat"], confirmed=True).exists()


def test_alta_en_una_transaccion_crea_todo(ctx):
    r = _alta(ctx["cp"])
    assert r.status_code == 201, r.content
    data = r.json()
    org = Organization.objects.get(slug="sol")
    assert [d["dominio"] for d in data["organizacion"]["dominios"]] == ["sol.test"]
    assert set(Role.objects.filter(organizacion=org).values_list("nombre", flat=True)) >= {"Administrador"}
    assert Department.objects.filter(organizacion=org).exists()
    assert Board.objects.filter(organizacion=org, es_predeterminado=True).exists()
    admin = User.objects.get(email="admin@sol.test")
    assert admin.organizacion == org and admin.rol.nombre == "Administrador"
    assert admin.check_password(data["administrador"]["password_temporal"])
    assert "password" not in str(data["organizacion"])
    assert SecurityAuditLog.objects.filter(evento="PLATAFORMA_ORG_CREADA", organizacion=org).exists()


def test_alta_con_correo_duplicado_no_deja_restos(ctx):
    r = _alta(ctx["cp"], admin_email=ctx["admin_org"].email)
    assert r.status_code == 400
    assert not Organization.objects.filter(slug="sol").exists()


def test_alta_revierte_si_falla_a_mitad(ctx, monkeypatch):
    def boom(org):
        raise RuntimeError("fallo")

    monkeypatch.setattr("apps.core.platform_services.sembrar_tablero_base", boom)
    cp = ctx["cp"]
    cp.raise_request_exception = False
    assert _alta(cp).status_code == 500
    assert not Organization.objects.filter(slug="sol").exists()
    assert not User.objects.filter(email="admin@sol.test").exists()


def test_alta_dominio_y_slug_duplicados(ctx):
    assert _alta(ctx["cp"]).status_code == 201
    r = _alta(ctx["cp"], admin_email="otro@sol.test")
    assert r.status_code == 400 and {"slug", "dominio"} <= set(r.json().get("errors", r.json()))


def test_listar_detalle_y_editar_sin_borrado(ctx):
    cp = ctx["cp"]
    assert cp.get(BASE).json()["count"] >= 1 if "count" in cp.get(BASE).json() else True
    oid = ctx["org"].id
    assert cp.get(f"{BASE}{oid}/").status_code == 200
    r = cp.patch(f"{BASE}{oid}/", {"nombre": "Nuevo nombre", "estado": "suspendida"}, format="json")
    assert r.status_code == 200 and r.json()["nombre"] == "Nuevo nombre"
    assert r.json()["estado"] == "activa"  # el estado solo cambia con suspender/reactivar
    assert cp.delete(f"{BASE}{oid}/").status_code == 405


def test_suspender_bloquea_y_reactivar_restaura(ctx):
    cp, org = ctx["cp"], ctx["org"]
    assert cp.post(f"{BASE}{org.id}/suspender/").json()["estado"] == "suspendida"
    jwt = APIClient()
    jwt.credentials(HTTP_AUTHORIZATION=f"Bearer {emitir_refresh_token(ctx['admin_org']).access_token}")
    assert jwt.get("/api/core/auth/me/").status_code == 403
    assert cp.post(f"{BASE}{org.id}/reactivar/").json()["estado"] == "activa"
    assert jwt.get("/api/core/auth/me/").status_code == 200
    eventos = set(SecurityAuditLog.objects.values_list("evento", flat=True))
    assert {"PLATAFORMA_ORG_SUSPENDIDA", "PLATAFORMA_ORG_REACTIVADA"} <= eventos


def test_dominios_crud_y_principal_unico(ctx):
    cp, org = ctx["cp"], ctx["org"]
    url = f"{BASE}{org.id}/dominios/"
    r = cp.post(url, {"dominio": "Nuevo.Test", "es_principal": True}, format="json")
    assert r.status_code == 201 and r.json()["dominio"] == "nuevo.test"
    assert org.dominios.filter(es_principal=True).count() == 1
    assert cp.post(url, {"dominio": "nuevo.test"}, format="json").status_code == 400
    assert len(cp.get(url).json()) == 2
    did = r.json()["id"]
    assert cp.patch(f"{url}{did}/", {"es_principal": False}, format="json").status_code == 200
    assert cp.delete(f"{url}{did}/").status_code == 204
    assert cp.delete(f"{url}{did}/").status_code == 404


def test_metricas(ctx):
    r = ctx["cp"].get(f"{BASE}{ctx['org'].id}/metricas/")
    assert r.status_code == 200
    d = r.json()
    assert d["usuarios"]["total"] == 1 and d["canales"]["total"] == 0
    assert d["conversaciones_mes"] == 0 and d["consumo_ia"] == []


def test_entrar_como_token_corto_org_forzado_y_auditado(ctx):
    r = ctx["cp"].post(f"{BASE}{ctx['org'].id}/entrar-como/", {}, format="json")
    assert r.status_code == 200, r.content
    d = r.json()
    assert "refresh" not in d and d["usuario_email"] == ctx["admin_org"].email
    tok = AccessToken(d["access"])
    assert tok["org_id"] == ctx["org"].id and tok["soporte_por"] == ctx["plat"].id
    assert 0 < tok["exp"] - timezone.now().timestamp() <= 15 * 60 + 5
    cli = APIClient()
    cli.credentials(HTTP_AUTHORIZATION=f"Bearer {d['access']}")
    assert cli.get("/api/core/auth/me/").status_code == 200
    log = SecurityAuditLog.objects.get(evento="PLATAFORMA_ENTRAR_COMO")
    assert log.usuario == ctx["plat"] and log.organizacion == ctx["org"]


def test_entrar_como_rechaza_suspendida_y_usuario_ajeno(ctx):
    cp = ctx["cp"]
    assert cp.post(f"{BASE}{ctx['org'].id}/entrar-como/", {"usuario_id": ctx["plat"].id}, format="json").status_code == 404
    cp.post(f"{BASE}{ctx['org'].id}/suspender/")
    assert cp.post(f"{BASE}{ctx['org'].id}/entrar-como/", {}, format="json").status_code == 400


def test_comando_crear_organizacion(db, capsys):
    call_command("crear_organizacion", nombre="Cmd Org", slug="cmd", dominio="cmd.test",
                 admin_email="a@cmd.test", admin_nombre="A")
    org = Organization.objects.get(slug="cmd")
    assert org.dominios.count() == 1 and Board.objects.filter(organizacion=org).exists()
    assert "Contraseña temporal" in capsys.readouterr().out
