import json
import secrets

from django.db import models
from simple_history.models import HistoricalRecords

from apps.core.crypto import decrypt_secret, encrypt_secret, mask_secret
from apps.core.models import Department, Organization
from apps.core.tenancy import OrgScopedManager


class Channel(models.Model):
    """Canal de comunicación omnicanal con credenciales cifradas en PostgreSQL."""

    class TipoCanal(models.TextChoices):
        WHATSAPP_CLOUD = "whatsapp_cloud", "WhatsApp Cloud API (Oficial)"
        WHATSAPP_QR = "whatsapp_qr", "WhatsApp Business QR (Evolution)"
        INSTAGRAM = "instagram", "Instagram (DM y Comentarios)"
        MESSENGER = "messenger", "Facebook Messenger"
        WEBCHAT = "webchat", "Chat Web Embebible"
        EMAIL = "email", "Correo Electrónico"
        TELEGRAM = "telegram", "Telegram Bot"

    class EstadoConexion(models.TextChoices):
        DESCONECTADO = "desconectado", "Desconectado"
        PENDIENTE_QR = "pendiente_qr", "Pendiente de escaneo QR"
        CONECTADO = "conectado", "Conectado"
        ERROR = "error", "Error de conexión"

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="canales"
    )
    nombre = models.CharField(max_length=120)
    tipo = models.CharField(max_length=24, choices=TipoCanal.choices, db_index=True)
    estado = models.CharField(
        max_length=20,
        choices=EstadoConexion.choices,
        default=EstadoConexion.DESCONECTADO,
        db_index=True,
    )
    activo = models.BooleanField(default=True)
    departamento_default = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="canales_default",
    )

    # Identificadores externos públicos (phone_number_id, page_id, ig_id, instance_name, widget_id)
    external_id = models.CharField(max_length=160, blank=True, default="", db_index=True)
    waba_id = models.CharField(max_length=120, blank=True, default="")
    numero_telefono = models.CharField(max_length=40, blank=True, default="")
    nombre_cuenta = models.CharField(max_length=120, blank=True, default="")
    api_base_url = models.URLField(blank=True, default="")

    # Credenciales cifradas en reposo con apps.core.crypto (Fernet / AES)
    _access_token_enc = models.TextField(db_column="access_token_enc", blank=True, default="")
    _app_secret_enc = models.TextField(db_column="app_secret_enc", blank=True, default="")
    _verify_token_enc = models.TextField(db_column="verify_token_enc", blank=True, default="")
    _extra_credentials_enc = models.TextField(
        db_column="extra_credentials_enc", blank=True, default=""
    )

    # Configuración editable desde UI (horarios, mensajes automáticos, opciones del canal)
    configuracion = models.JSONField(default=dict, blank=True)
    mensaje_bienvenida = models.TextField(blank=True, default="")
    mensaje_fuera_horario = models.TextField(blank=True, default="")
    horario_atencion = models.JSONField(default=dict, blank=True)

    # Estado operativo y enrutamiento de webhook
    webhook_public_token = models.CharField(max_length=64, unique=True, db_index=True, blank=True)
    ultimo_webhook_en = models.DateTimeField(null=True, blank=True)
    ultimo_error = models.TextField(blank=True, default="")
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Canal de Comunicación"
        verbose_name_plural = "Canales de Comunicación"
        ordering = ["nombre", "id"]
        indexes = [
            models.Index(fields=["organizacion", "tipo", "activo"]),
            models.Index(fields=["tipo", "external_id"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["tipo", "external_id"],
                condition=~models.Q(external_id=""),
                name="uniq_channel_tipo_external_id_non_empty",
            ),
        ]

    @property
    def uses_shared_evolution(self) -> bool:
        """True si el canal WhatsApp QR usa el servidor Evolution compartido por entorno."""
        return self.tipo == self.TipoCanal.WHATSAPP_QR and (
            not self.api_base_url or not self._access_token_enc
        )

    @property
    def shared_evolution_instance_name(self) -> str:
        """Nombre de instancia canónico y aislado por organización para Evolution compartido."""
        return f"org_{self.organizacion_id}_ch_{self.pk}"

    def save(self, *args, **kwargs):
        if not self.webhook_public_token:
            self.webhook_public_token = secrets.token_hex(16)
        if self.tipo == self.TipoCanal.WEBCHAT and not self.external_id:
            self.external_id = self.webhook_public_token
        super().save(*args, **kwargs)

    @property
    def access_token(self) -> str:
        return decrypt_secret(self._access_token_enc)

    @access_token.setter
    def access_token(self, value: str) -> None:
        self._access_token_enc = encrypt_secret(value.strip()) if value else ""

    @property
    def app_secret(self) -> str:
        return decrypt_secret(self._app_secret_enc)

    @app_secret.setter
    def app_secret(self, value: str) -> None:
        self._app_secret_enc = encrypt_secret(value.strip()) if value else ""

    @property
    def verify_token(self) -> str:
        return decrypt_secret(self._verify_token_enc)

    @verify_token.setter
    def verify_token(self, value: str) -> None:
        self._verify_token_enc = encrypt_secret(value.strip()) if value else ""

    @property
    def extra_credentials(self) -> dict:
        raw = decrypt_secret(self._extra_credentials_enc)
        if not raw:
            return {}
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    @extra_credentials.setter
    def extra_credentials(self, value: dict | None) -> None:
        if not value:
            self._extra_credentials_enc = ""
        else:
            self._extra_credentials_enc = encrypt_secret(json.dumps(value, ensure_ascii=False))

    @property
    def access_token_masked(self) -> str:
        return mask_secret(self.access_token)

    @property
    def app_secret_masked(self) -> str:
        return mask_secret(self.app_secret)

    @property
    def verify_token_masked(self) -> str:
        return mask_secret(self.verify_token)

    def __str__(self) -> str:
        return f"{self.nombre} ({self.get_tipo_display()})"


class WebhookEventLog(models.Model):
    """Registro auditable de webhooks recibidos para trazabilidad e idempotencia."""

    organizacion = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="webhook_logs",
    )
    canal = models.ForeignKey(
        Channel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="webhook_logs",
    )
    proveedor = models.CharField(max_length=32, db_index=True)
    evento_externo_id = models.CharField(max_length=160, blank=True, default="", db_index=True)
    tipo_evento = models.CharField(max_length=80, blank=True, default="")
    firma_valida = models.BooleanField(default=True)
    procesado = models.BooleanField(default=False)
    error = models.TextField(blank=True, default="")
    headers_resumen = models.JSONField(default=dict, blank=True)
    payload = models.JSONField(default=dict, blank=True)
    recibido_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Log de Webhook"
        verbose_name_plural = "Logs de Webhooks"
        ordering = ["-recibido_en"]

    def __str__(self) -> str:
        return f"[{self.proveedor}] {self.tipo_evento or 'webhook'} ({self.id})"


class OutboundCapture(models.Model):
    """Tabla de captura de envíos salientes cuando OUTBOUND_MODE=captura (y registro de envíos)."""

    class Modo(models.TextChoices):
        CAPTURA = "captura", "Captura (modo seguro)"
        LIVE = "live", "Producción (envío real)"

    class Estado(models.TextChoices):
        CAPTURADO = "capturado", "Capturado"
        ENVIADO = "enviado", "Enviado"
        ERROR = "error", "Error"

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="outbound_captures"
    )
    canal = models.ForeignKey(
        Channel, on_delete=models.CASCADE, related_name="outbound_captures"
    )
    modo = models.CharField(max_length=16, choices=Modo.choices, default=Modo.CAPTURA, db_index=True)
    destinatario = models.CharField(max_length=160, db_index=True)
    tipo_mensaje = models.CharField(max_length=32, default="text")
    endpoint_url = models.CharField(max_length=500, blank=True, default="")
    payload = models.JSONField(default=dict, blank=True)
    respuesta_simulada = models.JSONField(default=dict, blank=True)
    external_message_id = models.CharField(max_length=160, blank=True, default="", db_index=True)
    estado = models.CharField(max_length=24, choices=Estado.choices, default=Estado.CAPTURADO)
    error = models.TextField(blank=True, default="")
    conversacion_id_ref = models.BigIntegerField(null=True, blank=True, db_index=True)
    mensaje_id_ref = models.BigIntegerField(null=True, blank=True, db_index=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = OrgScopedManager()

    class Meta:
        verbose_name = "Envío Saliente / Captura"
        verbose_name_plural = "Envíos Salientes / Capturas"
        ordering = ["-creado_en"]

    def __str__(self) -> str:
        return f"[{self.modo}] {self.canal.tipo} -> {self.destinatario} ({self.estado})"


class EmailAccount(models.Model):
    """Cuenta de correo vinculada a un Channel tipo `email` (IMAP/SMTP, Gmail OAuth o Microsoft Graph)."""

    class Proveedor(models.TextChoices):
        IMAP_SMTP = "imap_smtp", "IMAP / SMTP Genérico"
        GMAIL = "gmail", "Google Gmail (OAuth 2.0)"
        GRAPH = "graph", "Microsoft 365 / Graph (OAuth 2.0)"

    class Estado(models.TextChoices):
        DESCONECTADO = "desconectado", "Desconectado"
        PENDIENTE_OAUTH = "pendiente_oauth", "Pendiente de autorización OAuth"
        CONECTADO = "conectado", "Conectado"
        ERROR = "error", "Error de conexión"

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="cuentas_correo"
    )
    canal = models.OneToOneField(
        Channel, on_delete=models.CASCADE, related_name="email_account"
    )
    proveedor = models.CharField(
        max_length=20, choices=Proveedor.choices, default=Proveedor.IMAP_SMTP, db_index=True
    )
    direccion_correo = models.EmailField(db_index=True)
    nombre_remitente = models.CharField(max_length=160, blank=True, default="")

    # IMAP / SMTP genérico
    imap_host = models.CharField(max_length=255, blank=True, default="")
    imap_port = models.PositiveIntegerField(default=993)
    imap_use_ssl = models.BooleanField(default=True)
    smtp_host = models.CharField(max_length=255, blank=True, default="")
    smtp_port = models.PositiveIntegerField(default=587)
    smtp_use_tls = models.BooleanField(default=True)
    smtp_use_ssl = models.BooleanField(default=False)
    usuario = models.CharField(max_length=255, blank=True, default="")

    # Credenciales y tokens OAuth cifrados con apps.core.crypto.encrypt_secret
    _password_enc = models.TextField(db_column="password_enc", blank=True, default="")
    oauth_client_id = models.CharField(max_length=255, blank=True, default="")
    _oauth_client_secret_enc = models.TextField(
        db_column="oauth_client_secret_enc", blank=True, default=""
    )
    _oauth_access_token_enc = models.TextField(
        db_column="oauth_access_token_enc", blank=True, default=""
    )
    _oauth_refresh_token_enc = models.TextField(
        db_column="oauth_refresh_token_enc", blank=True, default=""
    )
    oauth_token_expires_at = models.DateTimeField(null=True, blank=True)
    oauth_scopes = models.CharField(max_length=500, blank=True, default="")
    oauth_tenant_id = models.CharField(max_length=120, blank=True, default="common")
    _oauth_state_enc = models.TextField(db_column="oauth_state_enc", blank=True, default="")
    oauth_state_expires_at = models.DateTimeField(null=True, blank=True)

    # Sincronización y operación
    carpeta = models.CharField(max_length=120, default="INBOX")
    last_uid = models.BigIntegerField(default=0)
    limite_diario = models.PositiveIntegerField(default=500)
    firma_texto = models.TextField(blank=True, default="")
    firma_html = models.TextField(blank=True, default="")

    estado = models.CharField(
        max_length=24, choices=Estado.choices, default=Estado.DESCONECTADO, db_index=True
    )
    activo = models.BooleanField(default=True, db_index=True)
    ultimo_sync_en = models.DateTimeField(null=True, blank=True)
    ultimo_error = models.TextField(blank=True, default="")
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Cuenta de Correo"
        verbose_name_plural = "Cuentas de Correo"
        ordering = ["direccion_correo", "id"]
        indexes = [
            models.Index(fields=["organizacion", "proveedor", "activo"]),
            models.Index(fields=["organizacion", "direccion_correo"]),
        ]

    @property
    def password(self) -> str:
        return decrypt_secret(self._password_enc)

    @password.setter
    def password(self, value: str) -> None:
        self._password_enc = encrypt_secret(value.strip()) if value else ""

    @property
    def oauth_client_secret(self) -> str:
        return decrypt_secret(self._oauth_client_secret_enc)

    @oauth_client_secret.setter
    def oauth_client_secret(self, value: str) -> None:
        self._oauth_client_secret_enc = encrypt_secret(value.strip()) if value else ""

    @property
    def oauth_access_token(self) -> str:
        return decrypt_secret(self._oauth_access_token_enc)

    @oauth_access_token.setter
    def oauth_access_token(self, value: str) -> None:
        self._oauth_access_token_enc = encrypt_secret(value.strip()) if value else ""

    @property
    def oauth_refresh_token(self) -> str:
        return decrypt_secret(self._oauth_refresh_token_enc)

    @oauth_refresh_token.setter
    def oauth_refresh_token(self, value: str) -> None:
        self._oauth_refresh_token_enc = encrypt_secret(value.strip()) if value else ""

    @property
    def oauth_state(self) -> str:
        return decrypt_secret(self._oauth_state_enc)

    @oauth_state.setter
    def oauth_state(self, value: str) -> None:
        self._oauth_state_enc = encrypt_secret(value.strip()) if value else ""

    @property
    def password_masked(self) -> str:
        return mask_secret(self.password)

    @property
    def oauth_client_secret_masked(self) -> str:
        return mask_secret(self.oauth_client_secret)

    def __str__(self) -> str:
        return f"{self.direccion_correo} ({self.get_proveedor_display()})"


class EmailTemplate(models.Model):
    """Plantilla de correo electrónico con variables ({{nombre}}) y firma por área."""

    organizacion = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="plantillas_correo"
    )
    departamento = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="plantillas_correo",
    )
    nombre = models.CharField(max_length=120)
    asunto = models.CharField(max_length=200)
    cuerpo_texto = models.TextField(blank=True, default="")
    cuerpo_html = models.TextField(blank=True, default="")
    firma_area = models.TextField(blank=True, default="")
    variables = models.JSONField(default=list, blank=True)
    activo = models.BooleanField(default=True, db_index=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    objects = OrgScopedManager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "Plantilla de Correo"
        verbose_name_plural = "Plantillas de Correo"
        unique_together = [("organizacion", "nombre")]
        ordering = ["nombre", "id"]

    def __str__(self) -> str:
        return f"{self.nombre} — {self.asunto}"
