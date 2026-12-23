import runpy
import secrets
from pathlib import Path

from unittest.mock import patch

import pytest
from django.core import checks
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.exceptions import ImproperlyConfigured


def load_settings(monkeypatch, **overrides):
    values = {
        "DJANGO_ENV": "production",
        "DEBUG": "True",
        "DJANGO_ALLOWED_HOSTS": "workflow.example.org",
        "DJANGO_HSTS_SECONDS": "600",
        "SECRET_KEY": secrets.token_urlsafe(64),
    }
    for key, value in (values | overrides).items():
        monkeypatch.setenv(key, value)
    return runpy.run_path(str(Path(__file__).resolve().parents[2] / "config/settings.py"))


def test_https_and_logging(monkeypatch, settings, client):
    config = load_settings(monkeypatch)
    for key in ("SECURE_SSL_REDIRECT", "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE",
                "SECURE_HSTS_SECONDS", "DEBUG", "ALLOWED_HOSTS"):
        setattr(settings, key, config[key])
    assert not settings.DEBUG
    assert settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE
    assert config["LOGGING"]["loggers"]["workflow"]["handlers"] == ["console"]
    assert "file" not in config["LOGGING"]["handlers"]
    host = "workflow.example.org"
    redirect = client.get("/login/", HTTP_HOST=host)
    assert redirect.status_code == 301
    assert redirect.url == f"https://{host}/login/"
    page = client.get("/login/", secure=True, HTTP_HOST=host)
    assert page.status_code == 200
    assert page.headers["Strict-Transport-Security"] == "max-age=600"
    assert page.cookies["csrftoken"]["secure"]


@pytest.mark.parametrize("hosts", ["", "*", "workflow.example.org,*"])
def test_production_requires_hosts(monkeypatch, hosts):
    with pytest.raises(ImproperlyConfigured, match="DJANGO_ALLOWED_HOSTS"):
        load_settings(monkeypatch, DJANGO_ALLOWED_HOSTS=hosts)


def test_development_http(monkeypatch):
    config = load_settings(monkeypatch, DJANGO_ENV="development")
    assert config["DEBUG"]
    assert not config["SECURE_SSL_REDIRECT"]
    assert not config["SESSION_COOKIE_SECURE"] and not config["CSRF_COOKIE_SECURE"]
    assert config["SECURE_HSTS_SECONDS"] == 0


def test_release_gate(settings, capsys):
    settings.ENVIRONMENT = "production"
    issues = [checks.Warning("Optional preload", id="security.W021")]
    with patch("django.core.checks.run_checks", return_value=issues):
        call_command("check_release")
        assert "security.W021" in capsys.readouterr().out
        issues.append(checks.Warning("Missing HTTPS", id="security.W008"))
        with pytest.raises(CommandError, match="security.W008"):
            call_command("check_release")


def test_release_requires_models(settings, monkeypatch):
    settings.ENVIRONMENT = "production"
    monkeypatch.setattr("workflow.ml.inference.ML_AVAILABLE", False)
    with pytest.raises(CommandError, match="Priority model unavailable"):
        call_command("check_release")
