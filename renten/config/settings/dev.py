"""Local development settings. Put the variables in .env (see .env.example)."""

from .base import *  # noqa: F403
from .base import env

# Required: fail at startup, not on the first request.
SECRET_KEY = env.str("DJANGO_SECRET_KEY")

DEBUG = env.bool("DJANGO_DEBUG", default=True)

ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
