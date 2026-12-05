import os
import re

from django.db import migrations
from django.utils.text import slugify

_DOMAIN_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$"
)


def _resolver_dominio_por_defecto() -> str:
    env_domain = os.getenv("DEFAULT_ORGANIZATION_DOMAIN", "").strip().lower().rstrip(".")
    if env_domain and _DOMAIN_RE.match(env_domain):
        return env_domain
    return "localhost"


def _generar_slug_unico(nombre: str, nombre_corto: str, usados: set[str]) -> str:
    base = slugify(nombre or nombre_corto or "organizacion") or "organizacion"
    base = base[:70].strip("-") or "organizacion"
    candidato = base
    n = 2
    while candidato in usados:
        sufijo = f"-{n}"
        candidato = f"{base[: 80 - len(sufijo)]}{sufijo}"
        n += 1
    usados.add(candidato)
    return candidato


def _generar_dominio_unico(slug: str, preferido: str | None, usados: set[str]) -> str:
    if preferido and preferido not in usados:
        usados.add(preferido)
        return preferido
    base_label = slug[:63].strip("-") or "org"
    candidato = f"{base_label}.localhost"
    n = 2
    while candidato in usados:
        sufijo = f"-{n}"
        candidato = f"{base_label[: 63 - len(sufijo)]}{sufijo}.localhost"
        n += 1
    usados.add(candidato)
    return candidato


def migrar_organizaciones_y_dominios(apps, schema_editor):
    Organization = apps.get_model("core", "Organization")
    HistoricalOrganization = apps.get_model("core", "HistoricalOrganization")
    OrganizationDomain = apps.get_model("core", "OrganizationDomain")
    User = apps.get_model("core", "User")

    slugs_usados = {
        s.strip().lower()
        for s in Organization.objects.exclude(slug="").values_list("slug", flat=True)
    }
    dominios_usados = {
        d.strip().lower()
        for d in OrganizationDomain.objects.values_list("dominio", flat=True)
    }
    dominio_defecto = _resolver_dominio_por_defecto()
    slug_por_org: dict[int, str] = {}

    orgs = list(Organization.objects.all().order_by("id"))
    for idx, org in enumerate(orgs):
        org.estado = "activa" if org.activo else "suspendida"
        if org.slug:
            org.slug = org.slug.strip().lower()
            slugs_usados.add(org.slug)
        else:
            org.slug = _generar_slug_unico(org.nombre, org.nombre_corto, slugs_usados)
        org.save(update_fields=["slug", "estado"])
        slug_por_org[org.id] = org.slug

        if not OrganizationDomain.objects.filter(organizacion_id=org.id).exists():
            dominio = _generar_dominio_unico(
                org.slug,
                preferido=dominio_defecto if idx == 0 else None,
                usados=dominios_usados,
            )
            OrganizationDomain.objects.create(
                organizacion_id=org.id,
                dominio=dominio,
                es_principal=True,
            )

    for hist in HistoricalOrganization.objects.all().iterator():
        hist.estado = "activa" if hist.activo else "suspendida"
        if not hist.slug:
            hist.slug = (
                slug_por_org.get(hist.id)
                or slugify(hist.nombre or hist.nombre_corto or "organizacion")
                or "organizacion"
            )[:80]
        hist.save(update_fields=["slug", "estado"])

    primera_org = (
        Organization.objects.filter(estado="activa").order_by("id").first()
        or Organization.objects.order_by("id").first()
    )
    if primera_org is not None:
        User.objects.filter(organizacion__isnull=True, is_superuser=False).update(
            organizacion_id=primera_org.id
        )


def revertir_organizaciones_y_dominios(apps, schema_editor):
    Organization = apps.get_model("core", "Organization")
    HistoricalOrganization = apps.get_model("core", "HistoricalOrganization")

    for org in Organization.objects.all().iterator():
        org.activo = org.estado == "activa"
        org.save(update_fields=["activo"])

    for hist in HistoricalOrganization.objects.all().iterator():
        hist.activo = hist.estado == "activa"
        hist.save(update_fields=["activo"])


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0002_organization_estado_slug_and_domain"),
    ]

    operations = [
        migrations.RunPython(
            migrar_organizaciones_y_dominios,
            reverse_code=revertir_organizaciones_y_dominios,
        ),
    ]
