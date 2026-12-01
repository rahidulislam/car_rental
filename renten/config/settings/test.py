"""Settings for the test suite (pytest and ``manage.py test``)."""

from .base import *  # noqa: F403
from .base import SECRET_KEY

# A fixed key is fine here: test data is thrown away after each run.
SECRET_KEY = SECRET_KEY or "insecure-test-only-key-never-use-outside-tests"

DEBUG = False

# Fast hashing keeps user-creating tests quick.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
