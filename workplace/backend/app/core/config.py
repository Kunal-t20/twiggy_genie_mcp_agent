import re
from pathlib import Path
from typing import Literal, Self

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_DIR = BACKEND_DIR / "../../dataset"
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
JWT_SECRET_MIN_BYTES = {"HS256": 32, "HS384": 48, "HS512": 64}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = Field(default="Twiggy + Genie", min_length=1)
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    database_url: SecretStr
    database_ssl: Literal["auto", "disable", "verify-full"] = "auto"
    database_initialize_on_startup: bool = True
    database_pool_size: int = Field(default=5, ge=1)
    database_max_overflow: int = Field(default=2, ge=0)
    database_pool_timeout: float = Field(default=5, gt=0, allow_inf_nan=False)
    database_pool_recycle: int = Field(default=300, ge=1)
    database_connect_timeout: float = Field(default=5, gt=0, allow_inf_nan=False)
    secret_key: SecretStr
    algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: int = Field(default=30, ge=1)
    frontend_url: AnyHttpUrl = AnyHttpUrl("http://localhost:5173")
    dataset_dir: Path = DEFAULT_DATASET_DIR
    allowed_hosts: list[str] = Field(default_factory=list)
    eval_token_requests_per_minute: int = Field(default=0, ge=0, le=1_000)
    delivery_speed_kmh: float = Field(default=24, ge=1, le=150)
    delivery_overhead_minutes: int = Field(default=5, ge=0, le=120)
    confirmation_expire_minutes: int = Field(default=5, ge=1, le=60)
    order_simulation_step_seconds: int = Field(default=15, ge=1, le=3600)
    mcp_allowed_hosts: list[str] = Field(
        default_factory=lambda: [
            "127.0.0.1",
            "127.0.0.1:*",
            "localhost",
            "localhost:*",
            "[::1]",
            "[::1]:*",
        ]
    )
    mcp_allowed_origins: list[AnyHttpUrl] = Field(default_factory=list)
    genie_provider: Literal["gemini", "groq"] = "gemini"
    genie_model: str | None = None
    genie_api_key: SecretStr | None = None
    genie_mcp_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8000/mcp")
    genie_model_timeout: float = Field(default=15, gt=0, le=60)
    genie_tool_timeout: float = Field(default=6, gt=0, le=30)
    genie_turn_timeout: float = Field(default=45, gt=0, le=120)
    genie_max_output_tokens: int = Field(default=800, ge=128, le=4096)
    genie_max_graph_steps: int = Field(default=12, ge=3, le=30)
    genie_max_tool_calls: int = Field(default=10, ge=1, le=30)
    genie_max_identical_calls: int = Field(default=2, ge=1, le=5)
    genie_input_usd_per_million: float | None = Field(
        default=None, ge=0, allow_inf_nan=False
    )
    genie_output_usd_per_million: float | None = Field(
        default=None, ge=0, allow_inf_nan=False
    )

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: SecretStr) -> SecretStr:
        try:
            url = make_url(value.get_secret_value())
        except (ArgumentError, ValueError):
            raise ValueError("database URL must be a valid PostgreSQL URL") from None

        if (
            url.drivername not in {"postgres", "postgresql", "postgresql+asyncpg"}
            or not all((url.username, url.host, url.database))
            or (url.port is not None and not 1 <= url.port <= 65535)
        ):
            raise ValueError(
                "database URL requires PostgreSQL, a username, host and database"
            )
        if url.query.keys() - {"sslmode", "channel_binding"}:
            raise ValueError(
                "database URL supports only sslmode and channel_binding options"
            )
        if url.query.get("sslmode") not in {None, "disable", "require", "verify-full"}:
            raise ValueError(
                "database URL sslmode must be disable, require or verify-full"
            )
        if url.query.get("channel_binding") not in {None, "require"}:
            raise ValueError(
                "database URL channel_binding must be require when supplied"
            )
        return value

    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("JWT secret must be non-empty")
        return value

    @field_validator("frontend_url")
    @classmethod
    def validate_frontend_url(cls, value: AnyHttpUrl) -> AnyHttpUrl:
        if value.path not in {None, "/"} or any(
            field is not None
            for field in (value.username, value.password, value.query, value.fragment)
        ):
            raise ValueError("URL must be an HTTP(S) origin")
        return value

    @field_validator("allowed_hosts")
    @classmethod
    def validate_http_hosts(cls, values: list[str]) -> list[str]:
        for value in values:
            if not re.fullmatch(r"[A-Za-z0-9.-]+", value):
                raise ValueError(
                    "HTTP allowed hosts must be exact DNS names or IPv4 addresses"
                )
        return values

    @field_validator("mcp_allowed_hosts")
    @classmethod
    def validate_mcp_hosts(cls, values: list[str]) -> list[str]:
        if not values:
            raise ValueError("Configure at least one MCP Host value")
        for value in values:
            if value in {"127.0.0.1:*", "localhost:*", "[::1]:*"}:
                continue
            match = re.fullmatch(
                r"(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\])(?::([0-9]{1,5}))?", value
            )
            if not match or (match[1] is not None and not 1 <= int(match[1]) <= 65535):
                raise ValueError(
                    "Use exact MCP Host values with optional ports, or loopback port wildcards"
                )
        return values

    @field_validator("mcp_allowed_origins")
    @classmethod
    def validate_mcp_origins(cls, values: list[AnyHttpUrl]) -> list[AnyHttpUrl]:
        return [cls.validate_frontend_url(value) for value in values]

    @field_validator("genie_mcp_url")
    @classmethod
    def validate_genie_mcp_url(cls, url: AnyHttpUrl) -> AnyHttpUrl:
        if not (url.path or "").endswith("/mcp") or any(
            value is not None
            for value in (url.username, url.password, url.query, url.fragment)
        ):
            raise ValueError(
                "Genie MCP URL must end with /mcp and contain no user info, query or fragment"
            )
        if url.scheme != "https" and url.host not in {*LOOPBACK_HOSTS, "[::1]"}:
            raise ValueError("Remote Genie MCP connections require HTTPS")
        return url

    @field_validator("dataset_dir")
    @classmethod
    def resolve_dataset_directory(cls, value: Path) -> Path:
        return (BACKEND_DIR / value).resolve()

    @model_validator(mode="after")
    def validate_environment(self) -> Self:
        secret = self.secret_key.get_secret_value()
        minimum_bytes = JWT_SECRET_MIN_BYTES[self.algorithm]
        if len(secret.encode()) < minimum_bytes:
            raise ValueError(
                f"{self.algorithm} JWT secret must be at least {minimum_bytes} bytes"
            )
        if self.environment == "production":
            self.debug = False
            placeholder = secret.strip().lower().replace("_", "-")
            if len(set(placeholder)) == 1 or placeholder.startswith(
                (
                    "change-me",
                    "changeme",
                    "replace-me",
                    "replace-with",
                    "your-secret",
                    "development",
                    "test-secret",
                )
            ):
                raise ValueError(
                    "production JWT secret must be generated for this environment"
                )
        if not self.database_uses_tls and (
            self.environment == "production"
            or self.parsed_database_url.host not in LOOPBACK_HOSTS
        ):
            raise ValueError(
                "verified database TLS is required outside local development or tests"
            )
        return self

    @property
    def parsed_database_url(self) -> URL:
        return make_url(self.database_url.get_secret_value())

    @property
    def async_database_url(self) -> URL:
        return self.parsed_database_url.set(
            drivername="postgresql+asyncpg"
        ).difference_update_query(["sslmode", "channel_binding"])

    @property
    def database_uses_tls(self) -> bool:
        if self.database_ssl != "auto":
            return self.database_ssl == "verify-full"
        url = self.parsed_database_url
        if url.query.get("sslmode") is not None:
            return url.query["sslmode"] != "disable"
        return self.environment == "production" or url.host not in LOOPBACK_HOSTS

    @property
    def frontend_origin(self) -> str:
        return str(self.frontend_url).rstrip("/")
