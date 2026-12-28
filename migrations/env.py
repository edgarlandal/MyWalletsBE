from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.modules.auth.infrastructure import models as auth_models  # noqa: F401

# Importar los modelos registra sus tablas en Base.metadata para el autogenerate.
from app.modules.finance.infrastructure import models as finance_models  # noqa: F401
from app.modules.liabilities.infrastructure import (  # noqa: F401
    models as liabilities_models,
)
from app.modules.monthly_payments.infrastructure import (  # noqa: F401
    models as monthly_payments_models,
)
from app.modules.receivables.infrastructure import (  # noqa: F401
    models as receivables_models,
)
from app.shared.infrastructure import idempotency  # noqa: F401
from app.shared.infrastructure.base_model import Base

config = context.config
config.set_main_option("sqlalchemy.url", get_settings().database_url)
if config.config_file_name:
    fileConfig(config.config_file_name)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
