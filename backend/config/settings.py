import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlparse

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")

APP_ENV = os.getenv("APP_ENV", "development").lower()
DEBUG = APP_ENV != "production"
OUTBOUND_MODE = os.getenv("OUTBOUND_MODE", "captura" if DEBUG else "live").lower()

SECRET_KEY = os.getenv(
    "DJANGO_SECRET_KEY",
    "dev-insecure-secret-key-change-in-production-64-chars-minimum-0001",
)

if not DEBUG and (len(SECRET_KEY) < 50 or SECRET_KEY.startswith(("dev-insecure", "cambiar"))):
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY es débil o es el valor de ejemplo. Genera una con scripts/generar-env.sh."
    )

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,backend").split(",")
    if h.strip()
]
# Solo detrás de un proxy de confianza que sobrescriba X-Forwarded-Host (ver docs/MULTI_ORGANIZACION_OPERACION.md).
USE_X_FORWARDED_HOST = os.getenv("DJANGO_USE_X_FORWARDED_HOST", "false").lower() == "true"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "simple_history",
    "django_otp",
    "django_otp.plugins.otp_totp",
    # Local apps
    "apps.core",
    "apps.contacts",
    "apps.crm",
    "apps.ai_engine",
    "apps.flows",
    "apps.channels",
    "apps.inbox",
    "apps.campaigns",
    "apps.importacion",
    "apps.social",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.core.middleware.OrganizationContextMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# Database: PostgreSQL via DATABASE_URL, fallback to SQLite only for local isolated tests
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if DATABASE_URL:
    parsed = urlparse(DATABASE_URL)
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parsed.path.lstrip("/"),
            "USER": parsed.username or "",
            "PASSWORD": parsed.password or "",
            "HOST": parsed.hostname or "localhost",
            "PORT": str(parsed.port or 5432),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# Cache: PostgreSQL DatabaseCache (sin Redis), LocMem in dev/test if SQLite
if DATABASE_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": "django_cache",
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }

AUTH_USER_MODEL = "core.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "es"
TIME_ZONE = os.getenv("TIME_ZONE", "America/El_Salvador")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# CORS
CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("DJANGO_CORS_ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if o.strip()
]
CORS_ALLOW_CREDENTIALS = True

# DRF
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "apps.core.authentication.OrganizationJWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "PAGE_SIZE": 25,
    "EXCEPTION_HANDLER": "apps.core.exceptions.custom_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/minute",
        "user": "240/minute",
        "login": "10/minute",
    },
}

# Security headers & cookie hardening
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=14),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# Minutos de vida del token "entrar como" de soporte (administración de plataforma).
PLATAFORMA_ENTRAR_COMO_MINUTOS = int(os.getenv("PLATAFORMA_ENTRAR_COMO_MINUTOS", "15"))

SPECTACULAR_SETTINGS = {
    "TITLE": "CRM Comunicación & Redes Sociales API",
    "DESCRIPTION": "API REST de la plataforma propia de comunicación omnicanal, redes sociales, flujos e IA configurable.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "HabeasDataRequestEstadoEnum": "apps.contacts.models.HabeasDataRequest.Estado",
        "HabeasDataConsentEstadoEnum": "apps.contacts.models.Contact.HabeasDataEstado",
        "HabeasDataRequestTipoEnum": "apps.contacts.models.HabeasDataRequest.Tipo",
    },
}

# URL pública del backend: Meta descarga de aquí los adjuntos de publicaciones.
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "")
EVOLUTION_WEBHOOK_BASE_URL = os.getenv("EVOLUTION_WEBHOOK_BASE_URL", "")

FIELD_ENCRYPTION_KEY = os.getenv("FIELD_ENCRYPTION_KEY", "")

# Dimensión fija de los embeddings (columna pgvector + índice HNSW).
AI_EMBEDDING_DIMS = int(os.getenv("AI_EMBEDDING_DIMS", "1536"))

# Procrastinate (cola en PostgreSQL). Worker: `python manage.py procrastinate worker -q flujos`.
# Sus migraciones son solo PostgreSQL, por eso no se carga con el SQLite de pruebas locales.
if DATABASE_URL:
    INSTALLED_APPS.append("procrastinate.contrib.django")
# Desarrollo: los flujos se ejecutan en línea, sin worker. En producción se encolan.
FLOWS_SYNC = os.getenv("FLOWS_SYNC", "true" if DEBUG else "false").lower() == "true"

# Directorio configurable de respaldos PostgreSQL + media_data (solo lectura desde API)
BACKUP_DIR = os.getenv("BACKUP_DIR", str(BASE_DIR / "backups"))
BACKUP_RETENTION_DAYS = int(os.getenv("BACKUP_RETENTION_DAYS", "14"))

# Compatibilidad temporal de migración para webhooks Meta sin token en URL (solo 1 organización).
META_WEBHOOK_ALLOW_LEGACY_SINGLE_ORG = (
    os.getenv("META_WEBHOOK_ALLOW_LEGACY_SINGLE_ORG", "false").lower() == "true"
)

# Reportes semanales de IA (apps.ai_engine.reports).
AI_REPORT_MAX_MESSAGES = int(os.getenv("AI_REPORT_MAX_MESSAGES", "500"))
AI_REPORT_MAX_TOPICS = int(os.getenv("AI_REPORT_MAX_TOPICS", "5"))
AI_REPORT_TOPIC_SIMILARITY = float(os.getenv("AI_REPORT_TOPIC_SIMILARITY", "0.5"))
AI_REPORT_NEGATIVE_ALERT_PCT = float(os.getenv("AI_REPORT_NEGATIVE_ALERT_PCT", "20"))
AI_REPORT_NEGATIVE_MIN = int(os.getenv("AI_REPORT_NEGATIVE_MIN", "3"))

# Autenticación con Google (OAuth 2.0 / OIDC) a nivel de despliegue.
GOOGLE_OAUTH_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_OAUTH_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
GOOGLE_OAUTH_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "").strip()
