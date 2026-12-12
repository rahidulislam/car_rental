"""Contracts of the settings package and project layout (ADR-011)."""

import os
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest
from django.conf import settings
from django.db import connection

REPO_ROOT = Path(__file__).resolve().parents[3]

PROD_ENV = {
    "DJANGO_SECRET_KEY": "x" * 60,
    "DJANGO_ALLOWED_HOSTS": "renten.example",
    "DATABASE_URL": "postgres://u:p@db.example:5432/renten",
    "KYC_STORAGE_ROOT": "/srv/renten/kyc",
    "RENTEN_SECRETS_KEY": "dGVzdC1vbmx5LWtleS1uZXZlci11c2Utb3V0c2lkZXM=",
    "RENTEN_SITE_URL": "https://renten.example",
    "DEFAULT_FROM_EMAIL": "Renten <bookings@renten.example>",
    "EMAIL_HOST": "email-smtp.ap-south-1.amazonaws.com",
    "EMAIL_HOST_USER": "smtp-user",
    "EMAIL_HOST_PASSWORD": "smtp-password",
    "REDIS_URL": "redis://cache.example:6379/0",
}


def import_prod_settings(env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Import prod settings in a clean interpreter with only ``env`` set."""
    clean_env = {"PATH": os.environ.get("PATH", ""), **env}
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "import renten.config.settings.prod as s; print(s.DEBUG)",
        ],
        cwd=REPO_ROOT,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("missing", sorted(PROD_ENV))
def test_prod_settings_fail_closed_without_required_variable(missing: str) -> None:
    env = {key: value for key, value in PROD_ENV.items() if key != missing}

    result = import_prod_settings(env)

    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert missing in result.stderr


def test_prod_settings_load_with_all_variables_and_debug_off() -> None:
    result = import_prod_settings(PROD_ENV)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"


def test_settings_do_not_contain_the_leaked_legacy_secret_key() -> None:
    leaked_key_prefix = "%7*z)bqlljb"
    settings_dir = REPO_ROOT / "renten" / "config" / "settings"

    for path in settings_dir.glob("*.py"):
        assert leaked_key_prefix not in path.read_text(), path


def test_database_is_postgresql() -> None:
    assert connection.vendor == "postgresql"


def test_test_settings_use_a_throwaway_secret_key() -> None:
    assert settings.SECRET_KEY
    assert settings.DEBUG is False


def test_renten_platform_does_not_shadow_the_standard_library() -> None:
    import platform

    import renten.platform

    stdlib_dir = Path(sysconfig.get_paths()["stdlib"]).resolve()
    assert Path(platform.__file__).resolve().parent == stdlib_dir
    assert renten.platform.__name__ == "renten.platform"
