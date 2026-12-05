from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle


def _webhook_scope_prefix(request, view) -> str:
    kwargs = getattr(view, "kwargs", None) or {}
    token = (kwargs.get("webhook_token") or kwargs.get("token") or "").strip()
    if token:
        return f"tok_{token}"
    org = getattr(request, "organizacion", None)
    if org and getattr(org, "pk", None):
        return f"org_{org.pk}"
    return "shared"


class WebhookRateThrottle(SimpleRateThrottle):
    """Rate limit aislado por canal/token para webhooks entrantes (Meta / Evolution / Telegram)."""

    scope = "webhook"
    default_rate = "120/minute"

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(self.scope, self.default_rate)

    def get_cache_key(self, request, view):
        prefix = _webhook_scope_prefix(request, view)
        ident = f"{prefix}:{self.get_ident(request)}"
        return self.cache_format % {"scope": self.scope, "ident": ident}


class WebchatRateThrottle(SimpleRateThrottle):
    """Rate limit aislado por canal/token para mensajes públicos del widget WebChat."""

    scope = "webchat"
    default_rate = "60/minute"

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(self.scope, self.default_rate)

    def get_cache_key(self, request, view):
        prefix = _webhook_scope_prefix(request, view)
        ident = f"{prefix}:{self.get_ident(request)}"
        return self.cache_format % {"scope": self.scope, "ident": ident}


class EmailTestRateThrottle(SimpleRateThrottle):
    """Rate limit por organización/usuario para pruebas de conexión IMAP/SMTP/OAuth."""

    scope = "email_test"
    default_rate = "10/minute"

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(self.scope, self.default_rate)

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            org_id = getattr(request.user, "organizacion_id", None) or "none"
            ident = f"org_{org_id}:user_{request.user.pk}"
        else:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
