from decimal import Decimal

from django.conf import settings
from django.db import models
from simple_history.models import HistoricalRecords

from apps.core.models import Organization
from apps.core.tenancy import OrgScopedManager

from .fields import EmbeddingField

FUNCIONES_IA = [
    ("copiloto", "Copiloto en la bandeja"),
    ("respuesta_bot", "Respuesta automática de flujos"),
    ("clasificacion", "Clasificación de mensajes"),
    ("resumen", "Resumen de conversaciones"),
    ("embeddings", "Embeddings para la base de conocimiento"),
    ("transcripcion", "Transcripción de audios"),
    ("ocr", "OCR de documentos y fotos"),
    ("simulador", "Simulador de pruebas"),
]


class AIProviderConfig(models.Model):
    class Tipo(models.TextChoices):
        ANTHROPIC = "anthropic", "Anthropic"
        OPENAI = "openai", "OpenAI"
        GOOGLE = "google", "Google Gemini"
        OPENAI_COMPATIBLE = "openai_compatible", "OpenAI-Compatible"

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="proveedores_ia"
    )
    nombre = models.CharField(max_length=80)
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    base_url = models.URLField(blank=True, default="")
    api_key_cifrada = models.TextField(blank=True, default="")
    modelos = models.JSONField(default=list, blank=True)
    # {"modelo": {"entrada": USD por 1M tokens, "salida": USD por 1M tokens}}
    precios = models.JSONField(default=dict, blank=True)
    tope_diario_usd = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    tope_mensual_usd = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords(excluded_fields=["api_key_cifrada"])

    class Meta:
        verbose_name = "Proveedor de IA"
        verbose_name_plural = "Proveedores de IA"
        unique_together = [("organizacion", "nombre")]
        ordering = ["nombre"]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.tipo})"

    @property
    def modo_mock(self) -> bool:
        return not self.api_key_cifrada

    def calcular_costo(self, modelo: str, tokens_in: int, tokens_out: int) -> Decimal:
        p = (self.precios or {}).get(modelo) or {}
        costo = (
            Decimal(str(p.get("entrada", 0))) * tokens_in
            + Decimal(str(p.get("salida", 0))) * tokens_out
        ) / Decimal(1_000_000)
        return costo.quantize(Decimal("0.000001"))


class AITaskRoute(models.Model):
    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="rutas_ia"
    )
    funcion = models.CharField(max_length=30, choices=FUNCIONES_IA)
    proveedor = models.ForeignKey(
        AIProviderConfig, on_delete=models.CASCADE, related_name="rutas"
    )
    modelo = models.CharField(max_length=120)
    fallback_proveedor = models.ForeignKey(
        AIProviderConfig,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rutas_fallback",
    )
    fallback_modelo = models.CharField(max_length=120, blank=True, default="")
    temperatura = models.FloatField(default=0.3)
    max_tokens = models.PositiveIntegerField(default=1024)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Ruta de IA por función"
        verbose_name_plural = "Rutas de IA por función"
        unique_together = [("organizacion", "funcion")]
        ordering = ["funcion"]


class AIPrompt(models.Model):
    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="prompts_ia"
    )
    clave = models.SlugField(max_length=60)
    nombre = models.CharField(max_length=120)
    contenido = models.TextField()
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Prompt de IA"
        verbose_name_plural = "Prompts de IA"
        unique_together = [("organizacion", "clave")]
        ordering = ["clave"]


class AIUsageLog(models.Model):
    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="uso_ia"
    )
    funcion = models.CharField(max_length=30)
    # Identifica el origen (p. ej. conversación) para el freno anti-bucle.
    clave = models.CharField(max_length=80, blank=True, default="")
    proveedor = models.ForeignKey(
        AIProviderConfig, on_delete=models.SET_NULL, null=True, related_name="uso"
    )
    modelo = models.CharField(max_length=120, blank=True, default="")
    tokens_entrada = models.PositiveIntegerField(default=0)
    tokens_salida = models.PositiveIntegerField(default=0)
    costo_usd = models.DecimalField(max_digits=12, decimal_places=6, default=Decimal("0"))
    exito = models.BooleanField(default=True)
    es_mock = models.BooleanField(default=False)
    error = models.CharField(max_length=300, blank=True, default="")
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Registro de uso de IA"
        verbose_name_plural = "Registros de uso de IA"
        ordering = ["-creado_en"]
        indexes = [models.Index(fields=["organizacion", "funcion", "clave", "creado_en"])]


class KnowledgeDocument(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        INDEXADO = "indexado", "Indexado"
        ERROR = "error", "Error"

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="documentos_conocimiento"
    )
    titulo = models.CharField(max_length=200)
    fuente = models.CharField(max_length=300, blank=True, default="")
    contenido = models.TextField()
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.PENDIENTE)
    error = models.CharField(max_length=300, blank=True, default="")
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Documento de conocimiento"
        verbose_name_plural = "Documentos de conocimiento"
        ordering = ["-creado_en"]


class KnowledgeChunk(models.Model):
    documento = models.ForeignKey(
        KnowledgeDocument, on_delete=models.CASCADE, related_name="fragmentos"
    )
    orden = models.PositiveIntegerField()
    texto = models.TextField()
    # pgvector (dimensión = settings.AI_EMBEDDING_DIMS); en SQLite de pruebas se guarda como JSON.
    embedding = EmbeddingField(dimensions=1536, null=True, blank=True)

    objects = OrgScopedManager(org_field="documento__organizacion_id")

    class Meta:
        ordering = ["documento_id", "orden"]


class AIReport(models.Model):
    """Reporte semanal de IA por canal: resumen, temas frecuentes y alerta de sentimiento."""

    class Estado(models.TextChoices):
        OK = "ok", "Generado"
        SIN_DATOS = "sin_datos", "Sin mensajes en el periodo"
        PARCIAL = "parcial", "Sin resumen de IA"

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="reportes_ia"
    )
    canal = models.ForeignKey(
        "channels.Channel", on_delete=models.CASCADE, related_name="reportes_ia"
    )
    desde = models.DateField()
    hasta = models.DateField()
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.OK)
    resumen = models.TextField(blank=True, default="")
    # [{"tema": str, "mensajes": int, "ejemplos": [str]}]
    temas = models.JSONField(default=list, blank=True)
    total_mensajes = models.PositiveIntegerField(default=0)
    mensajes_negativos = models.PositiveIntegerField(default=0)
    porcentaje_negativo = models.FloatField(default=0)
    alerta_sentimiento = models.BooleanField(default=False, db_index=True)
    es_mock = models.BooleanField(default=False)
    costo_usd = models.DecimalField(max_digits=12, decimal_places=6, default=Decimal("0"))
    error = models.CharField(max_length=300, blank=True, default="")
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Reporte de IA"
        verbose_name_plural = "Reportes de IA"
        unique_together = [("canal", "desde", "hasta")]
        ordering = ["-hasta", "-creado_en", "-id"]


class ConversationSummary(models.Model):
    """Resumen de IA de una conversación, generado bajo demanda y visible en el contacto."""

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="resumenes_conversacion"
    )
    conversacion = models.ForeignKey(
        "inbox.Conversation", on_delete=models.CASCADE, related_name="resumenes_ia"
    )
    contacto = models.ForeignKey(
        "contacts.Contact", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="resumenes_ia",
    )
    texto = models.TextField()
    es_mock = models.BooleanField(default=False)
    costo_usd = models.DecimalField(max_digits=12, decimal_places=6, default=Decimal("0"))
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Resumen de conversación"
        verbose_name_plural = "Resúmenes de conversación"
        ordering = ["-creado_en", "-id"]
