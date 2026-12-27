from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import EXAMPLE_JWT_SECRET, Settings

ENV_EXAMPLE = Path(__file__).resolve().parents[3] / ".env.example"


def settings(secret: str) -> Settings:
    return Settings(_env_file=None, database_url="postgresql://x", jwt_secret_key=secret)


@pytest.mark.parametrize("secret", [EXAMPLE_JWT_SECRET, "clave-corta", ""])
def test_settings_reject_weak_jwt_secret_without_printing_it(secret: str) -> None:
    with pytest.raises(ValidationError) as error:
        settings(secret)

    assert "JWT_SECRET_KEY debe ser aleatorio" in str(error.value)
    assert "clave-corta" not in str(error.value)


def test_settings_accept_long_random_secret() -> None:
    assert settings("x" * 32).jwt_secret_key.get_secret_value() == "x" * 32


def test_example_secret_matches_env_example() -> None:
    assert f"JWT_SECRET_KEY={EXAMPLE_JWT_SECRET}\n" in ENV_EXAMPLE.read_text(encoding="utf-8")
