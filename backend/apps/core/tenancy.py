"""Aislamiento por organización basado en `contextvars` y manager ORM.

Cuando hay una organización activa en el contexto de la petición (o dentro de
`with org_context(org):`), `OrgScopedManager.get_queryset()` filtra
automáticamente por la organización actual. Fuera de contexto (migraciones,
admin de plataforma, comandos globales) devuelve el queryset sin filtro salvo
que se invoque `.for_org(org)`.
"""

from contextlib import contextmanager
from contextvars import ContextVar, Token

from django.db import models

_current_org_id: ContextVar[int | None] = ContextVar("cible_current_org_id", default=None)
_current_org: ContextVar[object | None] = ContextVar("cible_current_org", default=None)


def _resolve_org_id(org_or_id) -> int | None:
    if org_or_id is None:
        return None
    if isinstance(org_or_id, int):
        return org_or_id
    return getattr(org_or_id, "pk", None) or getattr(org_or_id, "id", None)


def get_current_org_id() -> int | None:
    """Devuelve el ID de la organización activa en el contexto actual, o None."""
    return _current_org_id.get()


def get_current_org():
    """Devuelve la instancia `Organization` activa en el contexto actual, o None."""
    return _current_org.get()


def set_current_org(org_or_id) -> tuple[Token, Token]:
    """Establece la organización activa en el contexto y devuelve tokens para restaurar."""
    org_id = _resolve_org_id(org_or_id)
    org_obj = None if isinstance(org_or_id, int) else org_or_id
    t_id = _current_org_id.set(org_id)
    t_obj = _current_org.set(org_obj)
    return (t_id, t_obj)


def reset_current_org(tokens: tuple[Token, Token]) -> None:
    """Restaura el estado previo del contexto de organización."""
    t_id, t_obj = tokens
    for var, token in ((_current_org_id, t_id), (_current_org, t_obj)):
        try:
            var.reset(token)
        except ValueError:
            # ASGI: el token nació en otro Context (hilo de sync_to_async); el Context actual se limpia a mano.
            var.set(None)


@contextmanager
def org_context(org_or_id):
    """Context manager que aísla consultas ORM a una organización específica."""
    tokens = set_current_org(org_or_id)
    try:
        yield
    finally:
        reset_current_org(tokens)


@contextmanager
def unrestricted_org_context():
    """Context manager que limpia temporalmente el filtro de organización (uso plataforma/tareas)."""
    tokens = set_current_org(None)
    try:
        yield
    finally:
        reset_current_org(tokens)


def bind_request_org(request, org) -> None:
    """Vincula la organización al request (y su HttpRequest subyacente) y al contextvar."""
    if request is None:
        return
    raw_req = getattr(request, "_request", request)
    request.organizacion = org
    if raw_req is not request:
        raw_req.organizacion = org
    if org is None:
        return
    existing_org_id = getattr(raw_req, "_bound_org_id", None)
    if existing_org_id == org.pk and get_current_org_id() == org.pk:
        return
    tokens = set_current_org(org)
    stack = getattr(raw_req, "_org_context_tokens", None)
    if stack is None:
        stack = []
        raw_req._org_context_tokens = stack
    stack.append(tokens)
    raw_req._bound_org_id = org.pk


def cleanup_request_org(request) -> None:
    """Restaura todos los tokens de contexto de organización asociados al request (idempotente)."""
    if request is None:
        return
    raw_req = getattr(request, "_request", request)
    stack = getattr(raw_req, "_org_context_tokens", None)
    if stack:
        while stack:
            reset_current_org(stack.pop())
    raw_req._bound_org_id = None


class OrgScopedQuerySet(models.QuerySet):
    """QuerySet con utilidades explícitas de filtrado por organización."""

    org_field: str = "organizacion_id"

    def for_org(self, org_or_id):
        org_id = _resolve_org_id(org_or_id)
        if org_id is None:
            return self.none()
        return self.filter(**{self.org_field: org_id})


class OrgScopedManager(models.Manager):
    """Manager que aplica automáticamente el filtro de `organizacion_id` desde el contextvar."""

    def __init__(self, org_field: str | None = None):
        super().__init__()
        self._explicit_org_field = org_field

    def contribute_to_class(self, model, name):
        super().contribute_to_class(model, name)
        if self._explicit_org_field:
            model._org_scoped_field = self._explicit_org_field
        elif not hasattr(model, "_org_scoped_field"):
            model._org_scoped_field = "organizacion_id"

    @property
    def org_field(self) -> str:
        if self._explicit_org_field:
            return self._explicit_org_field
        model = getattr(self, "model", None)
        if model is not None:
            return getattr(model, "_org_scoped_field", "organizacion_id")
        return "organizacion_id"

    def _base_queryset(self) -> OrgScopedQuerySet:
        qs = OrgScopedQuerySet(self.model, using=self._db)
        qs.org_field = self.org_field
        return qs

    def get_queryset(self):
        qs = self._base_queryset()
        org_id = get_current_org_id()
        if org_id is not None:
            return qs.filter(**{self.org_field: org_id})
        return qs

    def unscoped(self):
        """Devuelve el queryset completo sin filtro de contexto (solo tareas/plataforma)."""
        return self._base_queryset()

    def for_org(self, org_or_id):
        """Filtra explícitamente por una organización (ignora/reemplaza el contexto)."""
        return self._base_queryset().for_org(org_or_id)
