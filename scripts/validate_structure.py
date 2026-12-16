"""Valida que cada módulo cumpla la estructura definida en AGENTS.md."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "app"

REQUIRED_ROOT = [
    "AGENTS.md",
    "pyproject.toml",
    "Dockerfile",
    "docker-compose.yml",
    ".env.example",
    "alembic.ini",
    "migrations/env.py",
]
REQUIRED_APP = [
    "main.py",
    "core/config.py",
    "shared/domain",
    "shared/application",
    "shared/infrastructure/database.py",
    "modules",
]
REQUIRED_MODULE = [
    "domain/entities.py",
    "domain/repositories.py",
    "domain/exceptions.py",
    "application/dtos.py",
    "application/use_cases",
    "infrastructure/models.py",
    "infrastructure/repositories.py",
    "infrastructure/mappers.py",
    "presentation/router.py",
    "presentation/schemas.py",
    "presentation/dependencies.py",
    "public_api.py",
]


def missing(base: Path, items: list[str]) -> list[str]:
    return [str(base / item) for item in items if not (base / item).exists()]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]  # consola cp1252 en Windows
    errors = missing(ROOT, REQUIRED_ROOT) + missing(APP, REQUIRED_APP)
    modules_dir = APP / "modules"
    if modules_dir.exists():
        modules = sorted(
            p for p in modules_dir.iterdir() if p.is_dir() and not p.name.startswith("_")
        )
        for module in modules:
            errors += missing(module, REQUIRED_MODULE)
            if not (ROOT / "tests" / "unit" / "modules" / module.name).exists():
                errors.append(f"tests/unit/modules/{module.name} (faltan tests unitarios)")
    if errors:
        print("❌ Estructura inválida. Falta:")  # noqa: T201  # script de CLI
        for err in errors:
            print(f"  - {err}")  # noqa: T201  # script de CLI
        return 1
    print("✅ Estructura válida según AGENTS.md")  # noqa: T201  # script de CLI
    return 0


if __name__ == "__main__":
    sys.exit(main())
