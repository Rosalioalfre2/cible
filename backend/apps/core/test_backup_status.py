import json

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.core.models import Organization, Role, User


@pytest.mark.django_db
def test_backup_status_api_lists_manifests_and_respects_rbac(tmp_path, settings):
    call_command("seed_permisos")
    org = Organization.objects.first()
    admin_role = Role.objects.get(organizacion=org, nombre="Administrador")
    asesor_role = Role.objects.get(organizacion=org, nombre="Asesor de Atención")

    admin_org = User.objects.create_user(
        email="admin.backup@ong.org",
        password="SuperPassword2026!",
        nombre_completo="Admin Backup Org",
        organizacion=org,
        rol=admin_role,
        is_superuser=True,
    )
    platform_admin = User.objects.create_superuser(
        email="platform.backup@cible.org",
        password="PlatformPassword2026!",
        nombre_completo="Admin Plataforma",
        organizacion=None,
    )
    asesor = User.objects.create_user(
        email="asesor.backup@ong.org",
        password="AsesorPassword2026!",
        nombre_completo="Asesor Backup",
        organizacion=org,
        rol=asesor_role,
    )

    asesor_client = APIClient()
    asesor_client.force_authenticate(user=asesor)
    assert asesor_client.get("/api/core/respaldos/").status_code == 403

    # Un administrador de organización (incluso is_superuser con organización) NO puede ver respaldos globales
    admin_org_client = APIClient()
    admin_org_client.force_authenticate(user=admin_org)
    assert admin_org_client.get("/api/core/respaldos/").status_code == 403

    admin_client = APIClient()
    admin_client.force_authenticate(user=platform_admin)

    # Directorio inexistente -> responde 200 con directorio_existe=False
    missing_dir = tmp_path / "no_existe"
    settings.BACKUP_DIR = str(missing_dir)
    res_missing = admin_client.get("/api/core/respaldos/")
    assert res_missing.status_code == 200
    assert res_missing.data["directorio_existe"] is False
    assert res_missing.data["total_respaldos"] == 0

    # Directorio con manifiesto y archivo .dump real
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    db_file = backup_dir / "db_crm_comunicacion_20261204_020000.dump"
    db_file.write_bytes(b"PGDMP-fake-content-123456")
    media_file = backup_dir / "media_20261204_020000.tar.gz"
    media_file.write_bytes(b"tar-gz-fake")
    manifest = backup_dir / "manifest_20261204_020000.json"
    manifest.write_text(
        json.dumps(
            {
                "timestamp": "2026-12-04T02:00:00Z",
                "id": "20261204_020000",
                "status": "ok",
                "database": "crm_comunicacion",
                "pg_version": "16.4",
                "db_file": db_file.name,
                "db_size_bytes": db_file.stat().st_size,
                "db_sha256": "abc123",
                "media_file": media_file.name,
                "media_size_bytes": media_file.stat().st_size,
                "media_sha256": "def456",
            }
        ),
        encoding="utf-8",
    )

    settings.BACKUP_DIR = str(backup_dir)
    res = admin_client.get("/api/core/respaldos/")
    assert res.status_code == 200
    assert res.data["directorio_existe"] is True
    assert res.data["total_respaldos"] == 1
    assert res.data["respaldos"][0]["db_file"] == db_file.name
    assert res.data["respaldos"][0]["db_size_bytes"] == db_file.stat().st_size
    assert res.data["respaldos"][0]["media_file"] == media_file.name
    assert res.data["respaldos"][0]["tiene_manifest"] is True
