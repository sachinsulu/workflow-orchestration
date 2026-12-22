import runpy
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.exceptions import ImproperlyConfigured


def load_settings(**values):
    with patch.dict("os.environ", values, clear=True), patch("environ.Env.read_env"):
        return runpy.run_path(str(Path(__file__).with_name("settings.py")))


@pytest.mark.parametrize("secret", ["", "  ", "django-insecure-fallback-key"])
def test_reject_missing_or_placeholder_secret(secret):
    with pytest.raises(ImproperlyConfigured, match="SECRET_KEY"):
        load_settings(SECRET_KEY=secret)


def test_production_defaults_and_overrides():
    settings = load_settings(
        SECRET_KEY="test-only", DEBUG="True", DATABASE_URL="sqlite:///:memory:",
        REDIS_URL="redis://broker:6379/2", DJANGO_ALLOWED_HOSTS="example.org,example.net",
    )
    assert settings["DEBUG"] is False
    assert settings["ALLOWED_HOSTS"] == ["example.org", "example.net"]
    assert settings["DATABASES"]["default"]["NAME"] == ":memory:"
    assert settings["CELERY_BROKER_URL"] == settings["CELERY_RESULT_BACKEND"] == "redis://broker:6379/2"


def test_debug_requires_explicit_development():
    settings = load_settings(SECRET_KEY="test-only", DJANGO_ENV="development", DEBUG="True")
    assert settings["DEBUG"] is True
    assert settings["DATABASES"]["default"]["NAME"] == settings["BASE_DIR"] / "db.sqlite3"
    with pytest.raises(ImproperlyConfigured, match="DJANGO_ENV"):
        load_settings(SECRET_KEY="test-only", DJANGO_ENV="typo")
