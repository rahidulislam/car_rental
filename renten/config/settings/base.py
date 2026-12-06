"""Settings shared by every environment.

Values that differ per deployment come from environment variables only.
(``manage.py`` loads a local ``.env`` file for development; settings never
read one, so a developer's file cannot mask a missing production secret.)
Environment modules (``dev``, ``test``, ``prod``) import this one and
override only what they must.
"""

from pathlib import Path

import environ

# Repository root: settings/ -> config/ -> renten/ -> root.
BASE_DIR = Path(__file__).resolve().parents[3]

env = environ.Env()

# Local Docker database from compose.yaml; never used by prod settings.
LOCAL_DATABASE_URL = "postgres://renten:renten@localhost:5440/renten"

# Empty when unset, so Django refuses to start. Only test settings supply one.
SECRET_KEY = env.str("DJANGO_SECRET_KEY", default="")

DEBUG = False

ALLOWED_HOSTS: list[str] = env.list("DJANGO_ALLOWED_HOSTS", default=[])

# Fernet key that seals payment gateway credentials in the database
# (``renten.shared.secrets``). Empty means none can be stored or read.
RENTEN_SECRETS_KEY = env.str("RENTEN_SECRETS_KEY", default="")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    # Shared kernel
    "renten.shared.outbox.apps.OutboxConfig",
    "renten.shared.audit.apps.AuditConfig",
    # Rental contexts
    "renten.rental.fleet.apps.FleetConfig",
    "renten.rental.pricing.apps.PricingConfig",
    "renten.rental.customers.apps.CustomersConfig",
    "renten.rental.bookings.apps.BookingsConfig",
    "renten.rental.staff.apps.StaffConfig",
    "renten.rental.payments.apps.PaymentsConfig",
    "renten.rental.manage.apps.ManageConfig",
    # Legacy apps, replaced context by context (ADR-011).
    "home",
    "accounts",
    "car",
    "booking",
    # Third-party apps
    "crispy_forms",
    "crispy_bootstrap4",
]

AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "renten.config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "renten.config.wsgi.application"

# PostgreSQL only: the booking exclusion constraint (ADR-005) needs it.
DATABASES = {"default": env.db_url("DATABASE_URL", default=LOCAL_DATABASE_URL)}

_PASSWORD_VALIDATION = "django.contrib.auth.password_validation"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"{_PASSWORD_VALIDATION}.UserAttributeSimilarityValidator"},
    {"NAME": f"{_PASSWORD_VALIDATION}.MinimumLengthValidator"},
    {"NAME": f"{_PASSWORD_VALIDATION}.CommonPasswordValidator"},
    {"NAME": f"{_PASSWORD_VALIDATION}.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# KYC documents: private, outside MEDIA_ROOT, never given a URL. Where they
# live in production is an open question (data-localisation law), so prod
# settings require KYC_STORAGE_ROOT explicitly.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    "kyc": {
        "BACKEND": "renten.shared.storage.PrivateFileSystemStorage",
        "OPTIONS": {
            "location": env.str(
                "KYC_STORAGE_ROOT", default=str(BASE_DIR / "private" / "kyc")
            )
        },
    },
}

CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap4"
CRISPY_TEMPLATE_PACK = "bootstrap4"

# Keep integer primary keys so existing tables need no migration.
DEFAULT_AUTO_FIELD = "django.db.models.AutoField"
