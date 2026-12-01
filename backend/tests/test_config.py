import pytest

from backend import config


def test_development_accepts_default_secrets(monkeypatch):
    monkeypatch.setattr(config, "APP_ENV", "development")
    monkeypatch.setattr(config, "JWT_SECRET", config.DEFAULT_JWT_SECRET)
    config.validate_for_production()  # no error


@pytest.mark.parametrize("secret,password,fragment", [
    (config.DEFAULT_JWT_SECRET, "a-strong-admin-password", "JWT_SECRET"),
    ("too-short", "a-strong-admin-password", "JWT_SECRET"),
    ("x" * 40, config.DEFAULT_ADMIN_PASSWORD, "ADMIN_PASSWORD"),
])
def test_production_rejects_weak_secrets(monkeypatch, secret, password, fragment):
    monkeypatch.setattr(config, "APP_ENV", "production")
    monkeypatch.setattr(config, "JWT_SECRET", secret)
    monkeypatch.setattr(config, "ADMIN_PASSWORD", password)
    with pytest.raises(RuntimeError, match=fragment):
        config.validate_for_production()


def test_production_accepts_strong_settings(monkeypatch):
    monkeypatch.setattr(config, "APP_ENV", "production")
    monkeypatch.setattr(config, "JWT_SECRET", "x" * 40)
    monkeypatch.setattr(config, "ADMIN_PASSWORD", "a-strong-admin-password")
    config.validate_for_production()


def test_cors_origins_are_trimmed_and_non_empty():
    assert all(o and o == o.strip() for o in config.CORS_ORIGINS)
