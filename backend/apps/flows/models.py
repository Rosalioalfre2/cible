from django.conf import settings
from django.db import models
from simple_history.models import HistoricalRecords

from apps.core.models import Organization
from apps.core.tenancy import OrgScopedManager


class Flow(models.Model):
    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="flujos"
    )
    nombre = models.CharField(max_length=120)
    descripcion = models.CharField(max_length=300, blank=True, default="")
    activo = models.BooleanField(default=False)
    version_activa = models.ForeignKey(
        "FlowVersion", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Flujo"
        verbose_name_plural = "Flujos"
        unique_together = [("organizacion", "nombre")]
        ordering = ["nombre"]

    def __str__(self) -> str:
        return self.nombre


class FlowVersion(models.Model):
    class Estado(models.TextChoices):
        BORRADOR = "borrador", "Borrador"
        PUBLICADA = "publicada", "Publicada"
        ARCHIVADA = "archivada", "Archivada"

    flow = models.ForeignKey(Flow, on_delete=models.CASCADE, related_name="versiones")
    numero = models.PositiveIntegerField()
    # Formato compatible con @xyflow/react: {"nodes": [...], "edges": [...]}
    grafo = models.JSONField(default=dict)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.BORRADOR)
    nota = models.CharField(max_length=300, blank=True, default="")
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    publicada_en = models.DateTimeField(null=True, blank=True)

    objects = OrgScopedManager(org_field="flow__organizacion_id")

    class Meta:
        verbose_name = "Versión de flujo"
        verbose_name_plural = "Versiones de flujo"
        unique_together = [("flow", "numero")]
        ordering = ["-numero"]


class FlowRun(models.Model):
    class Estado(models.TextChoices):
        EN_CURSO = "en_curso", "En curso"
        ESPERANDO = "esperando", "Esperando"
        COMPLETADO = "completado", "Completado"
        DERIVADO = "derivado", "Derivado"
        ERROR = "error", "Error"

    flow = models.ForeignKey(Flow, on_delete=models.CASCADE, related_name="ejecuciones")
    version = models.ForeignKey(FlowVersion, on_delete=models.PROTECT, related_name="ejecuciones")
    # Referencias sueltas: inbox y contactos viven en otras apps.
    contacto_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    conversacion_id = models.BigIntegerField(null=True, blank=True, db_index=True)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.EN_CURSO)
    nodo_actual = models.CharField(max_length=60, blank=True, default="")
    esperando = models.CharField(max_length=20, blank=True, default="")  # menu|captura|espera
    contexto = models.JSONField(default=dict, blank=True)
    historial = models.JSONField(default=list, blank=True)
    reanudar_en = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True, default="")
    # Nodo donde falló: desde ahí se reintenta. `reintentos` cuenta solo los automáticos.
    error_nodo = models.CharField(max_length=60, blank=True, default="")
    reintentos = models.PositiveSmallIntegerField(default=0)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager(org_field="flow__organizacion_id")

    class Meta:
        verbose_name = "Ejecución de flujo"
        verbose_name_plural = "Ejecuciones de flujo"
        ordering = ["-creado_en"]


class FlowSettings(models.Model):
    """Reintentos automáticos de ejecuciones fallidas, configurables en BD (uno por organización)."""

    organizacion = models.OneToOneField(
        Organization, on_delete=models.CASCADE, related_name="config_flujos"
    )
    max_reintentos = models.PositiveSmallIntegerField(default=3)  # 0 = sin reintentos automáticos
    backoff_segundos = models.PositiveIntegerField(default=30)  # espera = base * 2^(intento-1)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Configuración de Flujos"
        verbose_name_plural = "Configuración de Flujos"
