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
    # Wagtail: editor content of the customer site (renten.rental.cms)
    "wagtail.sites",
    "wagtail.users",
    "wagtail.snippets",
    "wagtail.images",
    "wagtail.documents",
    "wagtail.search",
    "wagtail.admin",
    "wagtail",
    "modelcluster",
    "taggit",
    # Shared kernel
    "renten.shared.outbox.apps.OutboxConfig",
    "renten.shared.audit.apps.AuditConfig",
    # Rental contexts
    "renten.rental.accounts.apps.AccountsConfig",
    "renten.rental.fleet.apps.FleetConfig",
    "renten.rental.pricing.apps.PricingConfig",
    "renten.rental.customers.apps.CustomersConfig",
    "renten.rental.bookings.apps.BookingsConfig",
    "renten.rental.payments.apps.PaymentsConfig",
    "renten.rental.notifications.apps.NotificationsConfig",
    "renten.rental.manage.apps.ManageConfig",
    "renten.rental.storefront.apps.StorefrontConfig",
    "renten.rental.cms.apps.CmsConfig",
    "renten.rental.demo.apps.DemoConfig",
]

AUTH_USER_MODEL = "accounts.User"
# Staff sign in with their phone number or email (ADR-014).
AUTHENTICATION_BACKENDS = ["renten.rental.accounts.backends.PhoneOrEmailBackend"]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "renten.config.middleware.SiteLocaleMiddleware",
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
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "renten.rental.cms.context_processors.site_menus",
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
# The customer site is served under /bn/ and /en/ (i18n_patterns).
LANGUAGES = [("bn", "বাংলা"), ("en", "English")]
LOCALE_PATHS = [BASE_DIR / "locale"]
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


# Keep integer primary keys so existing tables need no migration.
DEFAULT_AUTO_FIELD = "django.db.models.AutoField"


# The rental company the customer site belongs to. One company in Phase 1;
# tenancy moves these to each company's settings. Left empty, the site
# leaves them out rather than showing made-up details.
RENTEN_COMPANY_NAME = env.str("RENTEN_COMPANY_NAME", default="Renten")
RENTEN_COMPANY_PHONE = env.str("RENTEN_COMPANY_PHONE", default="")
RENTEN_COMPANY_ADDRESS = env.str("RENTEN_COMPANY_ADDRESS", default="")
# The language "/" opens the customer site in.
RENTEN_SITE_LANGUAGE = env.str("RENTEN_SITE_LANGUAGE", default="bn")
# The company's time zone, for times in emails (one company in Phase 1).
RENTEN_TIME_ZONE = "Asia/Dhaka"
# The public site's address, for links in emails (no request to build from).
RENTEN_SITE_URL = env.str("RENTEN_SITE_URL", default="http://localhost:8000")

# Cache: Redis when REDIS_URL is set (production: shared rate-limit counts
# across web processes), else per-process memory for development and tests.
_REDIS_URL = env.str("REDIS_URL", default="")
CACHES = {
    "default": (
        {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": _REDIS_URL,
            "KEY_PREFIX": "renten",
        }
        if _REDIS_URL
        else {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
    )
}
# Trusted proxies in front of Django (Caddy in production): the client IP
# for rate limits is this many entries from the right of X-Forwarded-For.
RENTEN_PROXY_HOPS = env.int("RENTEN_PROXY_HOPS", default=0)

# Email (booking confirmations), Django 6.1 MAILERS. Any SMTP provider;
# without EMAIL_HOST the console backend prints emails instead of sending.
_EMAIL_HOST = env.str("EMAIL_HOST", default="")
MAILERS = {
    "default": (
        {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": _EMAIL_HOST,
                "port": env.int("EMAIL_PORT", default=587),
                "username": env.str("EMAIL_HOST_USER", default=""),
                "password": env.str("EMAIL_HOST_PASSWORD", default=""),
                "use_tls": env.bool("EMAIL_USE_TLS", default=True),
                "timeout": 20,
            },
        }
        if _EMAIL_HOST
        else {"BACKEND": "django.core.mail.backends.console.EmailBackend"}
    )
}
DEFAULT_FROM_EMAIL = env.str(
    "DEFAULT_FROM_EMAIL", default="Renten <bookings@localhost>"
)

# Wagtail (FR-13). Editors use /cms/; pages exist once per site language.
WAGTAIL_SITE_NAME = RENTEN_COMPANY_NAME
WAGTAILADMIN_BASE_URL = env.str(
    "WAGTAILADMIN_BASE_URL", default="http://localhost:8000"
)
WAGTAIL_I18N_ENABLED = True
WAGTAIL_CONTENT_LANGUAGES = LANGUAGES
