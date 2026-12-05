from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords

from apps.contacts.models import AlliedOrganization, Contact, ContactTag
from apps.core.models import HEX_COLOR_VALIDATOR, Department, Organization, User
from apps.core.tenancy import OrgScopedManager


class Board(models.Model):
    """Tablero de seguimiento configurable en PostgreSQL (Kanban, Lista, Calendario)."""

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="tableros_crm",
    )
    nombre = models.CharField(max_length=120)
    descripcion = models.CharField(max_length=255, blank=True, default="")
    icono = models.CharField(max_length=40, blank=True, default="kanban")
    color = models.CharField(
        max_length=7,
        default="#0d9488",
        validators=[HEX_COLOR_VALIDATOR],
    )
    es_predeterminado = models.BooleanField(default=False)
    departamento_responsable = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tableros_crm",
    )
    activo = models.BooleanField(default=True, db_index=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Tablero CRM"
        verbose_name_plural = "Tableros CRM"
        unique_together = [("organizacion", "nombre")]
        ordering = ["-es_predeterminado", "nombre"]

    def __str__(self) -> str:
        return self.nombre


class BoardStage(models.Model):
    """Etapa configurable de un tablero Kanban en PostgreSQL."""

    tablero = models.ForeignKey(
        Board,
        on_delete=models.CASCADE,
        related_name="etapas",
    )
    nombre = models.CharField(max_length=80)
    descripcion = models.CharField(max_length=200, blank=True, default="")
    color = models.CharField(
        max_length=7,
        default="#2563eb",
        validators=[HEX_COLOR_VALIDATOR],
    )
    orden = models.PositiveIntegerField(default=0, db_index=True)
    es_inicial = models.BooleanField(default=False)
    es_cierre_exitoso = models.BooleanField(default=False)
    es_cierre_descartado = models.BooleanField(default=False)
    sla_horas = models.PositiveIntegerField(null=True, blank=True)
    activo = models.BooleanField(default=True, db_index=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager(org_field="tablero__organizacion_id")
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Etapa de Tablero"
        verbose_name_plural = "Etapas de Tablero"
        unique_together = [("tablero", "nombre")]
        ordering = ["orden", "id"]

    def __str__(self) -> str:
        return f"{self.tablero.nombre} · {self.nombre}"


class ActivityType(models.Model):
    """Catálogo configurable de tipos de próxima actividad (llamada, reunión, etc.)."""

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="tipos_actividad_crm",
    )
    nombre = models.CharField(max_length=80)
    icono = models.CharField(max_length=40, blank=True, default="calendar")
    color = models.CharField(
        max_length=7,
        default="#7c3aed",
        validators=[HEX_COLOR_VALIDATOR],
    )
    dias_defecto = models.PositiveSmallIntegerField(default=1)
    orden = models.PositiveIntegerField(default=0)
    activo = models.BooleanField(default=True, db_index=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Tipo de Actividad"
        verbose_name_plural = "Tipos de Actividad"
        unique_together = [("organizacion", "nombre")]
        ordering = ["orden", "nombre"]

    def __str__(self) -> str:
        return self.nombre


class Case(models.Model):
    """Caso o solicitud de seguimiento en tablero con historial completo."""

    class Prioridad(models.TextChoices):
        BAJA = "baja", "Baja"
        MEDIA = "media", "Media"
        ALTA = "alta", "Alta"
        URGENTE = "urgente", "Urgente"

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="casos_crm",
    )
    codigo = models.CharField(max_length=30, blank=True, db_index=True)
    titulo = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True, default="")
    tablero = models.ForeignKey(
        Board,
        on_delete=models.PROTECT,
        related_name="casos",
    )
    etapa = models.ForeignKey(
        BoardStage,
        on_delete=models.PROTECT,
        related_name="casos",
    )
    contacto = models.ForeignKey(
        Contact,
        on_delete=models.PROTECT,
        related_name="casos",
    )
    organizacion_aliada = models.ForeignKey(
        AlliedOrganization,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="casos",
    )
    departamento = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="casos_crm",
    )
    asignado_a = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="casos_asignados",
    )
    creado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="casos_creados",
    )
    prioridad = models.CharField(
        max_length=20,
        choices=Prioridad.choices,
        default=Prioridad.MEDIA,
        db_index=True,
    )
    canal_origen = models.CharField(max_length=40, blank=True, default="manual")
    conversacion_id = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)
    fecha_limite = models.DateTimeField(null=True, blank=True, db_index=True)
    posicion = models.PositiveIntegerField(default=0, db_index=True)
    etiquetas = models.ManyToManyField(ContactTag, blank=True, related_name="casos")
    datos_extra = models.JSONField(default=dict, blank=True)
    cerrado_en = models.DateTimeField(null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)
    actualizado_en = models.DateTimeField(auto_now=True, db_index=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Caso / Solicitud"
        verbose_name_plural = "Casos / Solicitudes"
        unique_together = [("organizacion", "codigo")]
        ordering = ["posicion", "-actualizado_en", "-id"]

    def clean(self):
        if self.etapa_id and self.tablero_id and self.etapa.tablero_id != self.tablero_id:
            raise ValidationError("La etapa seleccionada no pertenece al tablero del caso.")

    def save(self, *args, **kwargs):
        if not self.organizacion_aliada_id and self.contacto_id and self.contacto.organizacion_aliada_id:
            self.organizacion_aliada_id = self.contacto.organizacion_aliada_id

        if self.etapa_id:
            es_cierre = self.etapa.es_cierre_exitoso or self.etapa.es_cierre_descartado
            if es_cierre and not self.cerrado_en:
                self.cerrado_en = timezone.now()
            elif not es_cierre and self.cerrado_en:
                self.cerrado_en = None

        is_new = self.pk is None
        if is_new and not self.codigo:
            # Valor temporal único antes de asignar código secuencial definitivo con pk
            self.codigo = f"TMP-{timezone.now().timestamp()}"
            super().save(*args, **kwargs)
            self.codigo = f"CASO-{self.pk:05d}"
            super().save(update_fields=["codigo"])
            return

        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"[{self.codigo}] {self.titulo}"


class CaseActivity(models.Model):
    """Próxima actividad planificada sobre un caso con semáforo (vencida/hoy/futura)."""

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        COMPLETADA = "completada", "Completada"
        CANCELADA = "cancelada", "Cancelada"

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="actividades_crm",
    )
    caso = models.ForeignKey(
        Case,
        on_delete=models.CASCADE,
        related_name="actividades",
    )
    tipo = models.ForeignKey(
        ActivityType,
        on_delete=models.PROTECT,
        related_name="actividades",
    )
    resumen = models.CharField(max_length=200)
    nota = models.TextField(blank=True, default="")
    fecha_vencimiento = models.DateField(db_index=True)
    hora_vencimiento = models.TimeField(null=True, blank=True)
    asignado_a = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="actividades_crm_asignadas",
    )
    creado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="actividades_crm_creadas",
    )
    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
        db_index=True,
    )
    completada_en = models.DateTimeField(null=True, blank=True)
    completada_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="actividades_crm_completadas",
    )
    resultado = models.TextField(blank=True, default="")
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Próxima Actividad"
        verbose_name_plural = "Próximas Actividades"
        ordering = ["fecha_vencimiento", "hora_vencimiento", "id"]

    @property
    def semaforo(self) -> str:
        if self.estado != self.Estado.PENDIENTE:
            return self.estado
        hoy = timezone.localdate()
        if self.fecha_vencimiento < hoy:
            return "vencida"
        if self.fecha_vencimiento == hoy:
            return "hoy"
        return "futura"

    def __str__(self) -> str:
        return f"{self.tipo.nombre}: {self.resumen} ({self.fecha_vencimiento})"


class CaseNote(models.Model):
    """Notas internas, menciones y eventos del sistema en el Chatter del caso."""

    class Tipo(models.TextChoices):
        NOTA = "nota", "Nota interna"
        LLAMADA = "llamada", "Registro de llamada"
        MENSAJE = "mensaje", "Mensaje"
        SISTEMA = "sistema", "Evento del sistema"

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="notas_crm",
    )
    caso = models.ForeignKey(
        Case,
        on_delete=models.CASCADE,
        related_name="notas_chatter",
    )
    autor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notas_crm_escritas",
    )
    tipo = models.CharField(
        max_length=30,
        choices=Tipo.choices,
        default=Tipo.NOTA,
    )
    cuerpo = models.TextField()
    menciones = models.ManyToManyField(
        User,
        blank=True,
        related_name="menciones_casos_crm",
    )
    es_interna = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Nota de Chatter"
        verbose_name_plural = "Notas de Chatter"
        ordering = ["-creado_en", "-id"]

    def __str__(self) -> str:
        return f"[{self.tipo}] Caso {self.caso_id}"


class CaseDerivation(models.Model):
    """Registro auditable de derivaciones de casos entre áreas/departamentos."""

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="derivaciones_crm",
    )
    caso = models.ForeignKey(
        Case,
        on_delete=models.CASCADE,
        related_name="derivaciones",
    )
    departamento_origen = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="derivaciones_salientes_crm",
    )
    departamento_destino = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="derivaciones_entrantes_crm",
    )
    usuario_origen = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="derivaciones_enviadas_crm",
    )
    usuario_destino = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="derivaciones_recibidas_crm",
    )
    derivado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="derivaciones_realizadas_crm",
    )
    motivo = models.TextField()
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Derivación de Caso"
        verbose_name_plural = "Derivaciones de Casos"
        ordering = ["-creado_en", "-id"]

    def __str__(self) -> str:
        return f"Caso {self.caso_id} -> {self.departamento_destino.nombre}"
