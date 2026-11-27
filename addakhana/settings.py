"""Django settings for Addakhana (আড্ডাখানা).

All secrets and environment-specific values come from environment variables.
On Toolforge they are set with `toolforge envvars`; locally, use a `.env`-style
export or the defaults below (development only).
"""
import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


DEBUG = env_bool("DJANGO_DEBUG", False)
TESTING = env_bool("ADDAKHANA_TESTING", False) or "pytest" in sys.modules

# The build service runs `manage.py help collectstatic` and then `manage.py collectstatic`
# while building the image, before any secrets exist.
BUILDING = "collectstatic" in sys.argv[1:3]

_DEV_SECRET = "dev-only-insecure-secret-key-change-me"
SECRET_KEY = env("DJANGO_SECRET_KEY", _DEV_SECRET)
if SECRET_KEY == _DEV_SECRET and not (DEBUG or TESTING or BUILDING):
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY in production.")

# Fernet key for field-level encryption (phone numbers, sensitive answers,
# provider credentials). Generate with:
#   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", "")
if not FIELD_ENCRYPTION_KEY and not (DEBUG or TESTING or BUILDING):
    raise ImproperlyConfigured("Set FIELD_ENCRYPTION_KEY in production.")

ALLOWED_HOSTS = [h.strip() for h in env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

# Public base URL of the tool, used in emails, SMS and wiki pages.
TOOL_URL = env("TOOL_URL", "http://localhost:8000").rstrip("/")
TOOL_CONTACT = env("TOOL_CONTACT", "https://bd.wikimedia.org")
# Public code repository, linked from the footer ("সোর্স কোড"). Empty hides the link.
SOURCE_URL = env("SOURCE_URL", "")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_q",
    "apps.core",
    "apps.accounts",
    "apps.communities",
    "apps.events",
    "apps.notify",
    "apps.wikisync",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.RequestIdMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    "apps.core.middleware.OnboardingMiddleware",
]

ROOT_URLCONF = "addakhana.urls"
WSGI_APPLICATION = "addakhana.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.site",
            ],
            "builtins": ["apps.core.templatetags.bn"],
        },
    },
]

# --- Database -----------------------------------------------------------
# On Toolforge, ToolsDB credentials are provided as environment variables.
TOOLSDB_USER = env("TOOL_TOOLSDB_USER")
if TOOLSDB_USER:
    import pymysql

    pymysql.version_info = (2, 2, 4, "final", 0)  # satisfy Django's mysqlclient version check
    pymysql.install_as_MySQLdb()
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": env("TOOLSDB_NAME", f"{TOOLSDB_USER}__addakhana"),
            "USER": TOOLSDB_USER,
            "PASSWORD": env("TOOL_TOOLSDB_PASSWORD", ""),
            "HOST": env("TOOLSDB_HOST", "tools.db.svc.wikimedia.cloud"),
            "OPTIONS": {"charset": "utf8mb4", "init_command": "SET sql_mode='STRICT_TRANS_TABLES'"},
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": env("SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:home"

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "addakhana_cache",
    }
}
if TESTING:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# --- Language and time --------------------------------------------------
LANGUAGE_CODE = "bn"
TIME_ZONE = "Asia/Dhaka"
USE_I18N = True
USE_TZ = True

# --- Static files -------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if (DEBUG or TESTING)
            else "whitenoise.storage.CompressedStaticFilesStorage"
        )
    },
}
# Serve straight from static/ too, so the site works whether or not collectstatic ran.
WHITENOISE_USE_FINDERS = True

import mimetypes  # noqa: E402

mimetypes.add_type("font/ttf", ".ttf")
mimetypes.add_type("font/woff2", ".woff2")
WHITENOISE_MIMETYPES = {".ttf": "font/ttf", ".woff2": "font/woff2"}

# --- Security -----------------------------------------------------------
SESSION_COOKIE_AGE = 14 * 24 * 3600
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if not DEBUG:
    SECURE_HSTS_SECONDS = 31536000

# Super admin actions require a login within this many seconds.
SUPERADMIN_RECENT_LOGIN_SECONDS = 3600

# --- Wikimedia ------------------------------------------------------------
WIKI_BASE = env("WIKI_BASE", "https://bd.wikimedia.org").rstrip("/")
WIKI_API = f"{WIKI_BASE}/w/api.php"
WIKI_REST = f"{WIKI_BASE}/w/rest.php"
WIKI_ARTICLE_URL = f"{WIKI_BASE}/wiki/"
META_API = env("META_API", "https://meta.wikimedia.org/w/api.php")

# OAuth 2.0 consumers, both limited to bd.wikimedia.org (see PLAN.md §2.4).
OAUTH_LOGIN_CLIENT_ID = env("OAUTH_LOGIN_CLIENT_ID", "")
OAUTH_LOGIN_CLIENT_SECRET = env("OAUTH_LOGIN_CLIENT_SECRET", "")
OAUTH_PUBLISH_CLIENT_ID = env("OAUTH_PUBLISH_CLIENT_ID", "")
OAUTH_PUBLISH_CLIENT_SECRET = env("OAUTH_PUBLISH_CLIENT_SECRET", "")

USER_AGENT = env(
    "ADDAKHANA_USER_AGENT",
    f"Addakhana/0.1 ({TOOL_URL}; {TOOL_CONTACT}) python-httpx",
)

# Local development only: log in as any username without OAuth.
DEV_LOGIN = env_bool("ADDAKHANA_DEV_LOGIN", DEBUG)
if DEV_LOGIN and not (DEBUG or TESTING):
    raise ImproperlyConfigured("ADDAKHANA_DEV_LOGIN must never be enabled in production.")

# Secret path segment for the Brevo delivery webhook.
BREVO_WEBHOOK_TOKEN = env("BREVO_WEBHOOK_TOKEN", "")

# --- Email (Django backend for the "console" and "toolforge" providers) ---
EMAIL_BACKEND = env(
    "DJANGO_EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend" if DEBUG else "django.core.mail.backends.smtp.EmailBackend",
)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "tools.addakhana@toolforge.org")

# --- Background jobs (django-q2, ORM broker: no Redis needed) -------------
Q_CLUSTER = {
    "name": "addakhana",
    "orm": "default",
    "workers": int(env("Q_WORKERS", "2")),
    "timeout": 300,
    "retry": 600,
    "max_attempts": 3,
    "catch_up": False,
    "sync": env_bool("Q_SYNC", DEBUG or TESTING),
}

# --- Logging --------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "redact": {"()": "apps.core.logging.RedactFilter"},
        "request_id": {"()": "apps.core.logging.RequestIdFilter"},
    },
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["redact", "request_id"],
            "formatter": "plain",
        },
        "database": {
            "class": "apps.core.logging.DatabaseLogHandler",
            "level": "INFO",
            "filters": ["redact", "request_id"],
        },
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "addakhana": {"handlers": ["console", "database"], "level": "INFO", "propagate": False},
        "django.request": {"handlers": ["console", "database"], "level": "WARNING", "propagate": False},
    },
}
if TESTING:
    LOGGING["loggers"]["addakhana"]["handlers"] = ["database"]
