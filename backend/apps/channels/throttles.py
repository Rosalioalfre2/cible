from rest_framework.settings import api_settings
from rest_framework.throttling import SimpleRateThrottle


class WebhookRateThrottle(SimpleRateThrottle):
    """Rate limit para webhooks entrantes (Meta / Evolution / Telegram)."""

    scope = "webhook"
    default_rate = "120/minute"

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(self.scope, self.default_rate)

    def get_cache_key(self, request, view):
        ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class WebchatRateThrottle(SimpleRateThrottle):
    """Rate limit para mensajes públicos del widget WebChat."""

    scope = "webchat"
    default_rate = "60/minute"

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(self.scope, self.default_rate)

    def get_cache_key(self, request, view):
        ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class EmailTestRateThrottle(SimpleRateThrottle):
    """Rate limit para pruebas de conexión IMAP/SMTP/OAuth (evita abuso como escáner)."""

    scope = "email_test"
    default_rate = "10/minute"

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES.get(self.scope, self.default_rate)

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = f"user_{request.user.pk}"
        else:
            ident = self.get_ident(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
