"""Base settings shared by every service.

Each service subclasses ``BaseServiceSettings`` in ``app/config.py``. Values come from
environment variables (see docker-compose.yml), case-insensitive: ``DB_HOST`` -> ``db_host``.
"""

from __future__ import annotations

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class BaseServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    service_name: str = "famtasks-service"
    environment: str = "development"
    log_level: str = "INFO"
    public_base_url: str = "http://localhost"

    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "famtasks"
    db_user: str = "postgres"
    db_password: SecretStr = SecretStr("")
    db_schema: str = "public"

    rabbitmq_url: SecretStr = SecretStr("amqp://guest:guest@localhost:5672/")
    rabbitmq_exchange: str = "famtasks.events"
    # Queue this service consumes from; None for publish-only services (user-service).
    rabbitmq_queue: str | None = None

    jwt_secret: SecretStr
    jwt_algorithm: str = "HS256"
    jwt_ttl_seconds: int = 900

    @property
    def database_url(self) -> URL:
        """asyncpg URL; ``URL.create`` escapes credentials, unlike string formatting."""
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.db_user,
            password=self.db_password.get_secret_value() or None,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )
