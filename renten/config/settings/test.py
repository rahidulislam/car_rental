"""Settings for the test suite (pytest and ``manage.py test``)."""

import tempfile

from .base import *  # noqa: F403
from .base import SECRET_KEY

# A fixed key is fine here: test data is thrown away after each run.
SECRET_KEY = SECRET_KEY or "insecure-test-only-key-never-use-outside-tests"

DEBUG = False

# Seals test gateway credentials only; a real key comes from the environment.
RENTEN_SECRETS_KEY = "dGVzdC1vbmx5LWtleS1uZXZlci11c2Utb3V0c2lkZXM="

# Fast hashing keeps user-creating tests quick.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Tests never write identity documents into the developer's private folder.
# ... and never write photos into the developer's media folder.
STORAGES = {
    **STORAGES,  # noqa: F405
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "kyc": {
        "BACKEND": "renten.shared.storage.PrivateFileSystemStorage",
        "OPTIONS": {"location": tempfile.mkdtemp(prefix="renten-kyc-test-")},
    },
}
