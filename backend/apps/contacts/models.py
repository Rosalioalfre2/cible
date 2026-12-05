from datetime import timedelta

from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords

from apps.core.models import HEX_COLOR_VALIDATOR, Organization, User
from apps.core.tenancy import OrgScopedManager


class AlliedOrganization(models.Model):
    """Organización aliada, institución o entidad comunitaria vinculada a la ONG."""

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="organizaciones_aliadas",
    )
    nombre = models.CharField(max_length=180)
    siglas = models.CharField(max_length=40, blank=True, default="")
    tipo = models.CharField(max_length=60, blank=True, default="aliada")
    sector = models.CharField(max_length=100, blank=True, default="")
    sitio_web = models.URLField(blank=True, default="")
    correo = models.EmailField(blank=True, default="")
    telefono = models.CharField(max_length=40, blank=True, default="")
    direccion = models.CharField(max_length=255, blank=True, default="")
    ciudad = models.CharField(max_length=100, blank=True, default="")
    pais = models.CharField(max_length=100, blank=True, default="")
    campos_dinamicos = models.JSONField(default=dict, blank=True)
    notas = models.TextField(blank=True, default="")
    activo = models.BooleanField(default=True, db_index=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Organización Aliada"
        verbose_name_plural = "Organizaciones Aliadas"
        unique_together = [("organizacion", "nombre")]
        ordering = ["nombre"]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.siglas})" if self.siglas else self.nombre


class ContactTag(models.Model):
    """Etiqueta configurable en BD para segmentar contactos y casos."""

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="etiquetas_contacto",
    )
    nombre = models.CharField(max_length=60)
    color = models.CharField(
        max_length=7,
        default="#0d9488",
        validators=[HEX_COLOR_VALIDATOR],
    )
    descripcion = models.CharField(max_length=180, blank=True, default="")
    creado_en = models.DateTimeField(auto_now_add=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Etiqueta de Contacto"
        verbose_name_plural = "Etiquetas de Contacto"
        unique_together = [("organizacion", "nombre")]
        ordering = ["nombre"]

    def __str__(self) -> str:
        return self.nombre


class CustomFieldDefinition(models.Model):
    """Definición en PostgreSQL de campos dinámicos para contactos u organizaciones aliadas."""

    class Entidad(models.TextChoices):
        CONTACTO = "contacto", "Contacto"
        ORGANIZACION_ALIADA = "organizacion_aliada", "Organización Aliada"

    class TipoDato(models.TextChoices):
        TEXTO = "texto", "Texto"
        NUMERO = "numero", "Número"
        FECHA = "fecha", "Fecha"
        BOOLEANO = "booleano", "Sí / No"
        SELECCION = "seleccion", "Lista de opciones"
        CORREO = "correo", "Correo"
        TELEFONO = "telefono", "Teléfono"
        URL = "url", "URL"

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="campos_dinamicos",
    )
    entidad = models.CharField(
        max_length=30,
        choices=Entidad.choices,
        default=Entidad.CONTACTO,
        db_index=True,
    )
    clave = models.SlugField(max_length=60)
    etiqueta = models.CharField(max_length=100)
    tipo = models.CharField(
        max_length=20,
        choices=TipoDato.choices,
        default=TipoDato.TEXTO,
    )
    opciones = models.JSONField(default=list, blank=True)
    requerido = models.BooleanField(default=False)
    orden = models.PositiveIntegerField(default=0)
    activo = models.BooleanField(default=True, db_index=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Campo Dinámico"
        verbose_name_plural = "Campos Dinámicos"
        unique_together = [("organizacion", "entidad", "clave")]
        ordering = ["entidad", "orden", "id"]

    def __str__(self) -> str:
        return f"{self.etiqueta} ({self.entidad})"


class Contact(models.Model):
    """Contacto 360° omnicanal con campos dinámicos y consentimiento Habeas Data."""

    class HabeasDataEstado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        OPT_IN = "opt_in", "Autorizado (Opt-In)"
        OPT_OUT = "opt_out", "Revocado (Opt-Out)"

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="contactos",
    )
    organizacion_aliada = models.ForeignKey(
        AlliedOrganization,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="contactos",
    )
    nombre = models.CharField(max_length=120)
    apellido = models.CharField(max_length=120, blank=True, default="")
    nombre_completo = models.CharField(max_length=240, blank=True, default="", db_index=True)
    correo = models.EmailField(blank=True, default="", db_index=True)
    telefono = models.CharField(max_length=40, blank=True, default="", db_index=True)
    whatsapp_id = models.CharField(max_length=60, blank=True, default="", db_index=True)
    instagram_handle = models.CharField(max_length=80, blank=True, default="")
    facebook_psid = models.CharField(max_length=80, blank=True, default="")
    cargo = models.CharField(max_length=120, blank=True, default="")
    ciudad = models.CharField(max_length=100, blank=True, default="")
    pais = models.CharField(max_length=100, blank=True, default="")
    canal_origen = models.CharField(max_length=40, blank=True, default="manual")
    propietario = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="contactos_asignados",
    )
    etiquetas = models.ManyToManyField(ContactTag, blank=True, related_name="contactos")
    campos_dinamicos = models.JSONField(default=dict, blank=True)
    notas = models.TextField(blank=True, default="")

    habeas_data_estado = models.CharField(
        max_length=20,
        choices=HabeasDataEstado.choices,
        default=HabeasDataEstado.PENDIENTE,
        db_index=True,
    )
    habeas_data_fecha = models.DateTimeField(null=True, blank=True)
    habeas_data_canal = models.CharField(max_length=40, blank=True, default="")
    habeas_data_nota = models.CharField(max_length=255, blank=True, default="")

    activo = models.BooleanField(default=True, db_index=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)
    actualizado_en = models.DateTimeField(auto_now=True, db_index=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Contacto"
        verbose_name_plural = "Contactos"
        ordering = ["-actualizado_en", "-id"]
        indexes = [
            models.Index(fields=["organizacion", "telefono"]),
            models.Index(fields=["organizacion", "correo"]),
            models.Index(fields=["organizacion", "habeas_data_estado"]),
        ]

    def save(self, *args, **kwargs):
        full = f"{self.nombre} {self.apellido}".strip()
        self.nombre_completo = full or self.nombre
        if self.correo:
            self.correo = self.correo.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.nombre_completo or self.correo or self.telefono or f"Contacto #{self.pk}"


class HabeasDataRecord(models.Model):
    """Bitácora inmutable de cambios de consentimiento Habeas Data (Opt-In / Opt-Out)."""

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="registros_habeas_data",
    )
    contacto = models.ForeignKey(
        Contact,
        on_delete=models.CASCADE,
        related_name="historial_habeas_data",
    )
    estado = models.CharField(
        max_length=20,
        choices=Contact.HabeasDataEstado.choices,
    )
    canal = models.CharField(max_length=40, blank=True, default="manual")
    fuente = models.CharField(max_length=160, blank=True, default="")
    evidencia = models.TextField(blank=True, default="")
    registrado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registros_habeas_data",
    )
    ip = models.GenericIPAddressField(null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Registro Habeas Data"
        verbose_name_plural = "Historial Habeas Data"
        ordering = ["-creado_en", "-id"]

    def __str__(self) -> str:
        return f"{self.contacto_id} -> {self.estado} ({self.creado_en})"


def _default_habeas_deadline():
    return timezone.localdate() + timedelta(days=15)


class HabeasDataRequest(models.Model):
    """Solicitud formal de derechos ARCO / Habeas Data (exportar, eliminar o anonimizar)."""

    class Tipo(models.TextChoices):
        EXPORTAR = "exportar", "Exportación de datos"
        ELIMINAR = "eliminar", "Eliminación definitiva"
        ANONIMIZAR = "anonimizar", "Anonimización de datos"

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        APROBADA = "aprobada", "Aprobada"
        COMPLETADA = "completada", "Completada"
        RECHAZADA = "rechazada", "Rechazada"
        CANCELADA = "cancelada", "Cancelada"

    class FormatoExportacion(models.TextChoices):
        JSON = "json", "JSON"
        CSV = "csv", "CSV"

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="solicitudes_habeas_data",
    )
    contacto = models.ForeignKey(
        Contact,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="solicitudes_habeas_data",
    )
    contacto_id_snapshot = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)
    contacto_resumen = models.CharField(max_length=240, blank=True, default="")
    codigo = models.CharField(max_length=32, blank=True, db_index=True)
    tipo = models.CharField(max_length=20, choices=Tipo.choices, db_index=True)
    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.PENDIENTE,
        db_index=True,
    )
    canal_solicitud = models.CharField(max_length=40, blank=True, default="manual")
    solicitante_nombre = models.CharField(max_length=160, blank=True, default="")
    solicitante_identificacion = models.CharField(max_length=120, blank=True, default="")
    motivo = models.TextField(blank=True, default="")
    formato_exportacion = models.CharField(
        max_length=10,
        choices=FormatoExportacion.choices,
        default=FormatoExportacion.JSON,
        blank=True,
    )
    fecha_limite = models.DateField(default=_default_habeas_deadline, db_index=True)

    solicitado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="solicitudes_hd_creadas",
    )
    aprobado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="solicitudes_hd_aprobadas",
    )
    ejecutado_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="solicitudes_hd_ejecutadas",
    )
    decision_nota = models.TextField(blank=True, default="")
    resultado_resumen = models.JSONField(default=dict, blank=True)

    aprobada_en = models.DateTimeField(null=True, blank=True)
    completada_en = models.DateTimeField(null=True, blank=True)
    rechazada_en = models.DateTimeField(null=True, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Solicitud Habeas Data"
        verbose_name_plural = "Solicitudes Habeas Data"
        unique_together = [("organizacion", "codigo")]
        ordering = ["-creado_en", "-id"]
        indexes = [
            models.Index(fields=["organizacion", "estado", "fecha_limite"]),
            models.Index(fields=["organizacion", "tipo"]),
        ]

    def save(self, *args, **kwargs):
        if self.contacto_id:
            if not self.contacto_id_snapshot:
                self.contacto_id_snapshot = self.contacto_id
            if not self.contacto_resumen:
                ident = self.contacto.correo or self.contacto.telefono or ""
                base = self.contacto.nombre_completo or f"Contacto #{self.contacto_id}"
                self.contacto_resumen = f"{base} ({ident})"[:240] if ident else base[:240]

        is_new = self.pk is None
        if is_new and not self.codigo:
            self.codigo = f"TMP-{timezone.now().timestamp()}"
            super().save(*args, **kwargs)
            self.codigo = f"HD-{self.pk:05d}"
            super().save(update_fields=["codigo"])
            return

        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"[{self.codigo}] {self.get_tipo_display()} ({self.estado})"
