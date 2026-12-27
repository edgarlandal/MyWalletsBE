from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_JWT_SECRET_BYTES = 32
# Valor público de .env.example: firmar con él permite falsificar cualquier sesión.
EXAMPLE_JWT_SECRET = "change-me-at-least-32-bytes-long-secret"  # noqa: S105


class Settings(BaseSettings):
    # hide_input: un error de validación no debe imprimir secretos en los logs.
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    app_name: str = "MyWallets API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str
    jwt_secret_key: SecretStr
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 30
    cors_origins: str = "http://localhost:3000"
    internal_service_token: str = ""
    log_level: str = "INFO"

    @field_validator("jwt_secret_key")
    @classmethod
    def reject_weak_secret(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value()
        if secret == EXAMPLE_JWT_SECRET or len(secret.encode()) < MIN_JWT_SECRET_BYTES:
            raise ValueError(
                "JWT_SECRET_KEY debe ser aleatorio y de al menos 32 bytes; genera uno con "
                'python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
