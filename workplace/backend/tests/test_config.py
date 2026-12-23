import ssl

import pytest
from pydantic import ValidationError

from app import db
from app.core.config import Settings


def settings_for(**overrides):
    values = {
        "database_url": "postgresql://tester:private-password@127.0.0.1:5433/sample",
        "secret_key": "phase-one-test-secret-with-enough-bytes",
    }
    return Settings(_env_file=None, **(values | overrides))


def test_required_configuration(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)
    assert {item["loc"] for item in error.value.errors()} >= {
        ("database_url",),
        ("secret_key",),
    }


@pytest.mark.parametrize(
    "overrides",
    [
        {"database_url": "mysql://u:private-password@localhost/db"},
        {"database_url": "postgres://u:private-password@localhost/db?host=example.com"},
        {"secret_key": " "},
        {"frontend_url": "https://example.com/frontend"},
        {"database_pool_size": 0},
        {"environment": "production", "secret_key": "short"},
        {"environment": "production", "database_ssl": "disable"},
        {
            "environment": "production",
            "secret_key": "change-me-to-a-long-random-production-secret",
        },
        {"environment": "production", "secret_key": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"},
        {"algorithm": "HS384"},
    ],
)
def test_invalid_configuration_is_rejected_without_echoing_secrets(overrides):
    with pytest.raises(ValidationError) as error:
        settings_for(**overrides)
    assert "private-password" not in str(error.value)
    assert "phase-one-test-secret" not in str(error.value)


def test_local_connection_configuration():
    settings = settings_for()
    assert settings.async_database_url.drivername == "postgresql+asyncpg"
    assert not settings.database_uses_tls
    assert settings.dataset_dir.is_absolute()
    assert "private-password" not in repr(settings)


def test_neon_uses_verified_tls_and_disables_production_debug(monkeypatch):
    settings = settings_for(
        environment="production",
        debug=True,
        database_url=(
            "postgresql://tester:private-password@db.example.neon.tech/neondb"
            "?sslmode=require&channel_binding=require"
        ),
    )
    assert not settings.debug
    assert not settings.async_database_url.query
    with pytest.raises(ValidationError, match="verified database TLS"):
        settings_for(
            database_url="postgresql://tester@db.example.neon.tech/neondb?sslmode=disable"
        )

    def capture_engine_configuration(url, **kwargs):
        return kwargs["connect_args"]["ssl"]

    monkeypatch.setattr(db, "create_async_engine", capture_engine_configuration)
    context = db.create_database_engine(settings)
    assert context.check_hostname
    assert context.verify_mode == ssl.CERT_REQUIRED
