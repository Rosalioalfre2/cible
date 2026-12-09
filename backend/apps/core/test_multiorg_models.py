import pytest
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from apps.core.admin import OrganizationAdmin, OrganizationDomainInline, UserAdmin
from apps.core.models import Organization, OrganizationDomain, User


@pytest.mark.django_db
def test_organization_slug_autogenerado_y_colisiones():
    org1 = Organization.objects.create(nombre="Fundación Esperanza")
    org2 = Organization.objects.create(nombre="Fundación Esperanza")
    org3 = Organization.objects.create(nombre="Fundación Esperanza")

    assert org1.slug == "fundacion-esperanza"
    assert org2.slug == "fundacion-esperanza-2"
    assert org3.slug == "fundacion-esperanza-3"
    assert org1.estado == Organization.Estado.ACTIVA
    assert org1.activo is True
    assert org1.creado_en is not None


@pytest.mark.django_db
def test_organization_slug_unico_y_no_vacio():
    org = Organization.objects.create(nombre="Org Uno", slug="Org-Personalizada")
    assert org.slug == "org-personalizada"

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Organization.objects.create(nombre="Org Dos", slug="org-personalizada")

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Organization.objects.create(nombre="Org Tres", slug="ORG-PERSONALIZADA")

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Organization.objects.filter(pk=org.pk).update(slug="")


@pytest.mark.django_db
def test_organization_estado_y_propiedad_activo():
    org = Organization.objects.create(nombre="Org Estado")
    assert org.estado == Organization.Estado.ACTIVA
    assert org.activo is True

    org.estado = Organization.Estado.SUSPENDIDA
    org.save(update_fields=["estado"])
    org.refresh_from_db()
    assert org.estado == Organization.Estado.SUSPENDIDA
    assert org.activo is False


@pytest.mark.django_db
def test_organization_domain_normalizacion_unicidad_y_principal():
    org_a = Organization.objects.create(nombre="Org A")
    org_b = Organization.objects.create(nombre="Org B")

    dom_principal = OrganizationDomain.objects.create(
        organizacion=org_a,
        dominio="  CRM.OrgA.ORG. ",
        es_principal=True,
    )
    assert dom_principal.dominio == "crm.orga.org"

    # Dominio secundario permitido en la misma organización
    dom_sec = OrganizationDomain.objects.create(
        organizacion=org_a,
        dominio="app.orga.org",
        es_principal=False,
    )
    assert dom_sec.es_principal is False

    # No se permite un segundo dominio principal para la misma organización
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            OrganizationDomain.objects.create(
                organizacion=org_a,
                dominio="otro.orga.org",
                es_principal=True,
            )

    # Otra organización sí puede tener su propio dominio principal
    dom_b = OrganizationDomain.objects.create(
        organizacion=org_b,
        dominio="crm.orgb.org",
        es_principal=True,
    )
    assert dom_b.es_principal is True

    # El dominio es único globalmente sin distinguir mayúsculas
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            OrganizationDomain.objects.create(
                organizacion=org_b,
                dominio="CRM.ORGA.ORG",
                es_principal=False,
            )

    # No se permite dominio vacío en BD
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            OrganizationDomain.objects.create(organizacion=org_b, dominio="   ")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "dominio_valido",
    ["localhost", "127.0.0.1", "crm.ejemplo.org", "sub-1.mi-org.co.sv"],
)
def test_organization_domain_validador_acepta_hosts_validos(dominio_valido):
    org = Organization.objects.create(nombre=f"Org {dominio_valido}")
    dom = OrganizationDomain(organizacion=org, dominio=dominio_valido)
    dom.full_clean()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "dominio_invalido",
    ["https://crm.ejemplo.org", "localhost:8000", "mi dominio.org", "-malo.org", "malo-.org", "a..b"],
)
def test_organization_domain_validador_rechaza_hosts_invalidos(dominio_invalido):
    org = Organization.objects.create(nombre="Org Inválida")
    dom = OrganizationDomain(organizacion=org, dominio=dominio_invalido)
    with pytest.raises(ValidationError):
        dom.full_clean()


@pytest.mark.django_db
def test_user_es_admin_plataforma_y_constraint():
    org = Organization.objects.create(nombre="Org Usuarios")

    # 1. Admin de plataforma: is_superuser=True y organizacion=None
    plat_admin = User.objects.create_superuser(
        email="plataforma@cible.org",
        password="SuperPassword2026!",
        organizacion=None,
    )
    assert plat_admin.es_admin_plataforma is True
    plat_admin.full_clean()

    # 2. Superusuario de organización: is_superuser=True y organizacion!=None
    org_admin = User.objects.create_superuser(
        email="admin-org@cible.org",
        password="SuperPassword2026!",
        organizacion=org,
    )
    assert org_admin.es_admin_plataforma is False
    org_admin.full_clean()

    # 3. Usuario estándar con organización
    normal = User.objects.create_user(
        email="agente@cible.org",
        password="UserPassword2026!",
        organizacion=org,
    )
    assert normal.es_admin_plataforma is False
    normal.full_clean()

    # 4. Usuario sin organización y sin is_superuser: rechazado por full_clean y por BD
    invalido = User(email="huerfano@cible.org", username="huerfano@cible.org", organizacion=None)
    with pytest.raises(ValidationError) as exc_info:
        invalido.full_clean()
    assert "organizacion" in exc_info.value.message_dict

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            User.objects.create_user(
                email="huerfano@cible.org",
                password="UserPassword2026!",
                organizacion=None,
            )

    # 5. No se puede quitar is_superuser a un admin de plataforma sin asignarle organización
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            plat_admin.is_superuser = False
            plat_admin.save(update_fields=["is_superuser"])

    # 6. No se puede dejar sin organización a un usuario normal
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            normal.organizacion = None
            normal.save(update_fields=["organizacion"])


@pytest.mark.django_db
def test_admin_registra_modelos_y_seed_permisos_crea_slug_y_dominio():
    assert Organization in admin.site._registry
    assert OrganizationDomain in admin.site._registry
    assert isinstance(admin.site._registry[Organization], OrganizationAdmin)
    assert OrganizationDomainInline in admin.site._registry[Organization].inlines
    assert "slug" in admin.site._registry[Organization].list_display
    assert "estado" in admin.site._registry[Organization].list_display

    user_admin = admin.site._registry[User]
    assert isinstance(user_admin, UserAdmin)
    plat_admin = User.objects.create_superuser(
        email="plat-admin-ui@cible.org",
        password="SuperPassword2026!",
        organizacion=None,
    )
    assert user_admin.es_admin_plataforma_col(plat_admin) is True

    # seed_permisos idempotente en entorno limpio crea slug y dominio por defecto
    call_command("seed_permisos")
    call_command("seed_permisos")
    org = Organization.objects.get(id=1)
    assert org.slug == "mi-organizacion"
    assert org.estado == Organization.Estado.ACTIVA
    dominios = list(org.dominios.all())
    assert len(dominios) == 1
    assert dominios[0].dominio == "localhost"
    assert dominios[0].es_principal is True


@pytest.mark.django_db(transaction=True)
def test_migracion_datos_organizaciones_dominios_y_reversion():
    migracion_inicial = [("core", "0001_initial")]
    migracion_final = [("core", "0004_finalize_organization_and_user_constraints")]

    executor = MigrationExecutor(connection)
    executor.migrate(migracion_inicial)

    try:
        old_apps = executor.loader.project_state(migracion_inicial).apps
        OldOrg = old_apps.get_model("core", "Organization")
        OldUser = old_apps.get_model("core", "User")

        org_activa = OldOrg.objects.create(
            nombre="Mi Organización",
            nombre_corto="Cible",
            activo=True,
        )
        org_inactiva = OldOrg.objects.create(
            nombre="Mi Organización",
            nombre_corto="Cible2",
            activo=False,
        )
        plat_admin = OldUser.objects.create(
            email="super@plataforma.org",
            username="super@plataforma.org",
            password="!",
            is_superuser=True,
            is_staff=True,
            organizacion_id=None,
        )
        huerfano = OldUser.objects.create(
            email="legacy@org.org",
            username="legacy@org.org",
            password="!",
            is_superuser=False,
            is_staff=False,
            organizacion_id=None,
        )

        # Ejecutar migración hacia adelante (0002 -> 0003 -> 0004)
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(migracion_final)

        new_apps = executor.loader.project_state(migracion_final).apps
        NewOrg = new_apps.get_model("core", "Organization")
        NewDomain = new_apps.get_model("core", "OrganizationDomain")
        NewUser = new_apps.get_model("core", "User")

        o1 = NewOrg.objects.get(pk=org_activa.pk)
        o2 = NewOrg.objects.get(pk=org_inactiva.pk)
        assert o1.slug == "mi-organizacion"
        assert o1.estado == "activa"
        assert o2.slug == "mi-organizacion-2"
        assert o2.estado == "suspendida"

        d1 = NewDomain.objects.get(organizacion_id=o1.pk)
        d2 = NewDomain.objects.get(organizacion_id=o2.pk)
        assert d1.dominio == "localhost"
        assert d1.es_principal is True
        assert d2.dominio == "mi-organizacion-2.localhost"
        assert d2.es_principal is True

        # El superusuario de plataforma conserva organizacion=None
        u_plat = NewUser.objects.get(pk=plat_admin.pk)
        assert u_plat.organizacion_id is None
        assert u_plat.is_superuser is True

        # El usuario legado sin organización fue asignado a la organización activa
        u_legacy = NewUser.objects.get(pk=huerfano.pk)
        assert u_legacy.organizacion_id == o1.pk

        # Probar reversión completa (0004 -> 0001_initial) restaurando activo
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(migracion_inicial)

        reverted_apps = executor.loader.project_state(migracion_inicial).apps
        RevOrg = reverted_apps.get_model("core", "Organization")
        assert RevOrg.objects.get(pk=org_activa.pk).activo is True
        assert RevOrg.objects.get(pk=org_inactiva.pk).activo is False
    finally:
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        # Restaura el esquema final de todas las apps: revertir core desaplica las migraciones
        # de otras apps que dependen de él (p. ej. inbox.0004) y otras pruebas necesitan sus columnas.
        executor.migrate(executor.loader.graph.leaf_nodes())
        User.objects.filter(email__in=["super@plataforma.org", "legacy@org.org"]).delete()
        Organization.objects.filter(slug__in=["mi-organizacion", "mi-organizacion-2"]).delete()
