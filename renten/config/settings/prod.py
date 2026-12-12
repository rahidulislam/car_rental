"""Production settings. Every secret and host must come from the environment."""

from .base import *  # noqa: F403
from .base import env

# No defaults: a missing value stops the process at startup (fail closed).
SECRET_KEY = env.str("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
DATABASES = {"default": env.db_url("DATABASE_URL")}
RENTEN_SECRETS_KEY = env.str("RENTEN_SECRETS_KEY")
RENTEN_SITE_URL = env.str("RENTEN_SITE_URL")
DEFAULT_FROM_EMAIL = env.str("DEFAULT_FROM_EMAIL")
# Rate limits need one counter store shared by every web process.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env.str("REDIS_URL"),
        "KEY_PREFIX": "renten",
    }
}
RENTEN_PROXY_HOPS = env.int("RENTEN_PROXY_HOPS", default=1)
# Booking emails go through Amazon SES SMTP (owner decision 2026-12-12).
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": env.str("EMAIL_HOST"),
            "port": env.int("EMAIL_PORT", default=587),
            "username": env.str("EMAIL_HOST_USER"),
            "password": env.str("EMAIL_HOST_PASSWORD"),
            "use_tls": env.bool("EMAIL_USE_TLS", default=True),
            "timeout": 20,
        },
    }
}
STORAGES = {
    **STORAGES,  # noqa: F405
    "kyc": {
        "BACKEND": "renten.shared.storage.PrivateFileSystemStorage",
        "OPTIONS": {"location": env.str("KYC_STORAGE_ROOT")},
    },
}

# TLS terminates at the edge proxy (Caddy), which sets X-Forwarded-Proto.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Start with one hour; raise to a year once HTTPS is verified on every domain.
SECURE_HSTS_SECONDS = env.int("DJANGO_SECURE_HSTS_SECONDS", default=3600)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True

SILENCED_SYSTEM_CHECKS = [
    # HSTS preload is a long-lived commitment for the whole domain; the owner
    # decides it once the production domain is final (open question in the
    # system design).
    "security.W021",
]
