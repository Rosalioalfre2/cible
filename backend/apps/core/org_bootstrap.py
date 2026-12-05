"""Siembra reutilizable de permisos, roles y áreas (la usan `seed_permisos` y el alta de organizaciones)."""

from apps.core.models import Department, Organization, PermissionCode, Role
from apps.core.permissions_catalog import AREAS_BASE, PERMISOS_CATALOGO, ROLES_BASE


def sembrar_permisos() -> int:
    """Sincroniza el catálogo global de permisos. Devuelve cuántos se crearon."""
    creados = 0
    for codigo, descripcion in PERMISOS_CATALOGO:
        modulo, entidad, accion = codigo.split(":", 2)
        _, created = PermissionCode.objects.update_or_create(
            codigo=codigo,
            defaults={
                "modulo": modulo,
                "entidad": entidad,
                "accion": accion,
                "descripcion": descripcion,
            },
        )
        creados += int(created)
    return creados


def sembrar_roles(org: Organization) -> dict[str, Role]:
    permisos_by_code = {p.codigo: p for p in PermissionCode.objects.all()}
    roles = {}
    for nombre_rol, cfg in ROLES_BASE.items():
        rol, _ = Role.objects.update_or_create(
            organizacion=org,
            nombre=nombre_rol,
            defaults={"descripcion": cfg["descripcion"], "es_sistema": True},
        )
        rol.permisos.set([permisos_by_code[c] for c in cfg["permisos"] if c in permisos_by_code])
        roles[nombre_rol] = rol
    return roles


def sembrar_areas(org: Organization) -> list[Department]:
    return [
        Department.objects.get_or_create(
            organizacion=org, nombre=nombre, defaults={"descripcion": desc, "color": color}
        )[0]
        for nombre, desc, color in AREAS_BASE
    ]
