"""Pruebas de Fase 3: marca por dominio/slug y JWT con `org_id` verificado."""

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.core.authentication import emitir_refresh_token
from apps.core.models import Organization, OrganizationDomain, Role, User


@pytest.fixture
def dos_orgs(db, settings):
    settings.ALLOWED_HOSTS = ["localhost", "orgb.test", "testserver"]
    call_command("seed_permisos")
    org_a = Organization.objects.get(slug="mi-organizacion")
    org_b = Organization.objects.create(nombre="Organización B", nombre_corto="OrgB", slug="org-b")
    OrganizationDomain.objects.create(organizacion=org_b, dominio="orgb.test", es_principal=True)
    rol_a = Role.objects.get(organizacion=org_a, nombre="Administrador")
    admin_a = User.objects.create_user(
        email="admin.a@orga.test",
        password="Password2026!A",
        nombre_completo="Admin A",
        organizacion=org_a,
        rol=rol_a,
    )
    platform = User.objects.create_superuser(
        email="plataforma@cible.test",
        password="Platform2026!X",
        nombre_completo="Plataforma",
        organizacion=None,
    )
    return {"org_a": org_a, "org_b": org_b, "admin_a": admin_a, "platform": platform}


def _bearer(access: str) -> APIClient:
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return c


@pytest.mark.django_db
def test_branding_resuelve_organizacion_por_host(dos_orgs):
    c = APIClient()
    r_a = c.get("/api/core/branding/", HTTP_HOST="localhost:8000")
    assert r_a.status_code == 200
    assert r_a.data["id"] == dos_orgs["org_a"].id

    r_b = c.get("/api/core/branding/", HTTP_HOST="orgb.test")
    assert r_b.status_code == 200
    assert r_b.data["id"] == dos_orgs["org_b"].id
    assert r_b.data["nombre"] == "Organización B"


@pytest.mark.django_db
def test_branding_host_desconocido_devuelve_404_sin_crear_organizacion(dos_orgs, settings):
    settings.ALLOWED_HOSTS = ["*"]
    total = Organization.objects.count()
    r = APIClient().get("/api/core/branding/", HTTP_HOST="no-registrado.test")
    assert r.status_code == 404
    assert Organization.objects.count() == total


@pytest.mark.django_db
def test_branding_slug_es_respaldo_solo_si_el_host_no_tiene_dominio(dos_orgs, settings):
    settings.ALLOWED_HOSTS = ["*"]
    c = APIClient()
    r = c.get("/api/core/branding/?slug=org-b", HTTP_HOST="no-registrado.test")
    assert r.status_code == 200
    assert r.data["id"] == dos_orgs["org_b"].id

    # Un dominio registrado manda sobre el slug pedido
    r_host = c.get("/api/core/branding/?slug=org-b", HTTP_HOST="localhost")
    assert r_host.status_code == 200
    assert r_host.data["id"] == dos_orgs["org_a"].id

    assert c.get("/api/core/branding/?slug=no-existe", HTTP_HOST="no-registrado.test").status_code == 404


@pytest.mark.django_db
def test_login_emite_jwt_con_org_id(dos_orgs):
    r = APIClient().post(
        "/api/core/auth/login/",
        {"email": "admin.a@orga.test", "password": "Password2026!A"},
        format="json",
    )
    assert r.status_code == 200
    assert AccessToken(r.data["access"])["org_id"] == dos_orgs["org_a"].id


@pytest.mark.django_db
def test_jwt_con_org_id_ajeno_se_rechaza(dos_orgs):
    admin_a = dos_orgs["admin_a"]
    token = emitir_refresh_token(admin_a).access_token
    token["org_id"] = dos_orgs["org_b"].id  # token de A reclamando B
    assert _bearer(str(token)).get("/api/core/auth/me/").status_code == 401


@pytest.mark.django_db
def test_jwt_sin_org_id_de_usuario_de_organizacion_se_rechaza(dos_orgs):
    refresh = emitir_refresh_token(dos_orgs["admin_a"])
    del refresh["org_id"]
    assert _bearer(str(refresh.access_token)).get("/api/core/auth/me/").status_code == 401


@pytest.mark.django_db
def test_jwt_de_admin_plataforma_con_org_id_nulo_es_valido(dos_orgs):
    token = emitir_refresh_token(dos_orgs["platform"]).access_token
    assert _bearer(str(token)).get("/api/core/auth/me/").status_code == 200


@pytest.mark.django_db
def test_refresh_rechaza_token_con_org_id_ajeno(dos_orgs):
    refresh = emitir_refresh_token(dos_orgs["admin_a"])
    refresh["org_id"] = dos_orgs["org_b"].id
    r = APIClient().post("/api/core/auth/refresh/", {"refresh": str(refresh)}, format="json")
    assert r.status_code == 401
