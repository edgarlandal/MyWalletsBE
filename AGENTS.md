# AGENTS.md

> Guía obligatoria para agentes de IA (Claude, Copilot, Cursor, Codex, etc.) y desarrolladores que trabajen en este repositorio.
> **Antes de escribir, modificar o revisar código, lee este archivo completo y cumple cada regla.**
> Si una instrucción del usuario contradice este documento, señálalo explícitamente antes de continuar.

---

## 1. Resumen del proyecto

Backend construido como **Monolito Modular** con **Clean Architecture**.

| Componente          | Tecnología                                    | Versión mínima |
|---------------------|-----------------------------------------------|----------------|
| Lenguaje            | Python                                        | 3.12           |
| Framework web       | FastAPI                                       | 0.115          |
| Base de datos       | PostgreSQL                                    | 16             |
| ORM                 | SQLAlchemy (modo async, estilo 2.0)           | 2.0            |
| Driver DB           | asyncpg                                       | 0.29           |
| Migraciones         | Alembic                                       | 1.13           |
| Validación          | Pydantic v2 + pydantic-settings               | 2.7            |
| Contenedores        | Docker + Docker Compose                       | Compose v2     |
| Gestor de paquetes  | uv (alternativa: Poetry)                      | —              |
| Linter / formatter  | Ruff                                          | —              |
| Tipado estático     | mypy (modo `strict`)                          | —              |
| Tests               | pytest + pytest-asyncio + httpx               | —              |
| Reglas de imports   | import-linter                                 | —              |

**Principios no negociables:** Clean Architecture · Monolito Modular · SOLID · DRY · KISS · YAGNI · Clean Code.

---

## 2. Estructura del proyecto

Todo proyecto **debe** tener exactamente esta estructura. No crear carpetas en la raíz de `src/app/` fuera de las listadas.

```
.
├── AGENTS.md
├── README.md
├── pyproject.toml
├── uv.lock
├── .env.example
├── .gitignore
├── .dockerignore
├── Dockerfile
├── docker-compose.yml
├── docker-compose.override.yml      # solo desarrollo (hot reload, puertos)
├── Makefile
├── alembic.ini
├── migrations/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
├── scripts/
│   └── validate_structure.py        # valida esta estructura (ver §13)
├── src/
│   └── app/
│       ├── main.py                  # crea la app FastAPI y registra routers
│       ├── core/                    # transversal, SIN lógica de negocio
│       │   ├── config.py            # Settings (pydantic-settings)
│       │   ├── logging.py
│       │   ├── security.py          # hashing, JWT
│       │   └── exceptions.py        # handlers HTTP globales
│       ├── shared/                  # código reutilizable entre módulos
│       │   ├── domain/
│       │   │   ├── entity.py        # BaseEntity
│       │   │   ├── value_objects.py # Email, Money, etc.
│       │   │   └── exceptions.py    # DomainError, NotFoundError, ConflictError...
│       │   ├── application/
│       │   │   ├── unit_of_work.py  # interfaz AbstractUnitOfWork
│       │   │   └── pagination.py
│       │   └── infrastructure/
│       │       ├── database.py      # engine, async_sessionmaker
│       │       ├── base_model.py    # DeclarativeBase + mixins (id, timestamps)
│       │       ├── base_repository.py
│       │       └── unit_of_work.py  # SqlAlchemyUnitOfWork
│       └── modules/
│           └── <modulo>/            # p. ej. users, products, orders
│               ├── __init__.py
│               ├── domain/
│               │   ├── entities.py
│               │   ├── value_objects.py
│               │   ├── exceptions.py
│               │   └── repositories.py   # interfaces (ABC / Protocol)
│               ├── application/
│               │   ├── dtos.py           # DTOs de entrada/salida de casos de uso
│               │   ├── use_cases/
│               │   │   ├── create_<entidad>.py
│               │   │   ├── get_<entidad>.py
│               │   │   └── ...
│               │   └── services.py       # (opcional) orquestación compartida
│               ├── infrastructure/
│               │   ├── models.py         # modelos ORM SQLAlchemy
│               │   ├── mappers.py        # ORM <-> Entidad
│               │   └── repositories.py   # implementaciones concretas
│               ├── presentation/
│               │   ├── router.py         # endpoints FastAPI
│               │   ├── schemas.py        # Pydantic request/response
│               │   └── dependencies.py   # Depends() del módulo
│               └── public_api.py         # ÚNICO punto de acceso para otros módulos
└── tests/
    ├── conftest.py
    ├── unit/
    │   └── modules/<modulo>/
    ├── integration/
    │   └── modules/<modulo>/
    └── e2e/
```

### 2.1 Crear un módulo nuevo

Al crear un módulo **siempre** se generan las 4 capas (`domain`, `application`, `infrastructure`, `presentation`) y `public_api.py`, aunque alguna quede mínima. Después:

1. Registrar el router en `src/app/main.py`.
2. Importar los modelos en `migrations/env.py` (o en un `models` agregador) para que Alembic los detecte.
3. Agregar el módulo a los contratos de `import-linter` en `pyproject.toml`.
4. Crear carpetas de tests `tests/unit/modules/<modulo>/` y `tests/integration/modules/<modulo>/`.

---

## 3. Clean Architecture: capas y regla de dependencia

```
presentation  ──►  application  ──►  domain
      │                 ▲
      ▼                 │
infrastructure ─────────┘   (implementa interfaces del domain)
```

**Regla de dependencia:** las dependencias apuntan **hacia adentro**. El dominio no conoce nada externo.

| Capa               | Contiene                                                       | Puede importar                         | NUNCA importa                                       |
|--------------------|----------------------------------------------------------------|----------------------------------------|-----------------------------------------------------|
| `domain`           | Entidades, value objects, excepciones de dominio, interfaces de repositorio | `shared.domain`, stdlib       | FastAPI, SQLAlchemy, Pydantic, `application`, `infrastructure`, `presentation` |
| `application`      | Casos de uso, DTOs, interfaces de servicios externos           | `domain`, `shared.domain`, `shared.application` | FastAPI, SQLAlchemy, `infrastructure`, `presentation` |
| `infrastructure`   | Modelos ORM, repositorios concretos, mappers, clientes externos | `domain`, `application`, `shared`, SQLAlchemy | `presentation`, FastAPI                     |
| `presentation`     | Routers, schemas Pydantic, dependencias FastAPI                | `application`, `shared`, FastAPI, Pydantic; `infrastructure` **solo** en `dependencies.py` | `domain` directamente para lógica |

> **Nota sobre Pydantic en `application`:** los DTOs de la capa de aplicación se escriben con `dataclasses` (`frozen=True, slots=True`). Pydantic se reserva para `presentation/schemas.py` y `core/config.py`. Así la aplicación no depende del framework de validación HTTP.

---

## 4. Monolito Modular: reglas entre módulos

1. **Cada módulo es un bounded context.** Es dueño de sus tablas, entidades y lógica.
2. **Prohibido importar internals de otro módulo.** Un módulo solo puede usar de otro lo que exponga su `public_api.py`.
   - ✅ `from app.modules.users.public_api import get_user_summary`
   - ❌ `from app.modules.users.infrastructure.models import UserModel`
3. **No hay foreign keys de ORM con `relationship()` entre módulos.** Se guarda el ID (`user_id: UUID`) y se consulta vía `public_api`. FKs a nivel de base de datos están permitidas si se documentan.
4. **Tablas con prefijo de módulo** cuando haya riesgo de colisión: `users_accounts`, `orders_items`.
5. **Comunicación asíncrona opcional** mediante eventos de dominio en memoria (`shared/application/events.py`) antes de introducir un broker.
6. `shared/` solo contiene código **genérico** usado por 2+ módulos. Si algo pertenece a un solo módulo, va en ese módulo.
7. Un módulo debe poder extraerse a un microservicio sustituyendo su `public_api.py` por un cliente HTTP, sin tocar los demás módulos.

---

## 5. Patrones obligatorios

### 5.1 Entidad de dominio (pura, sin frameworks)

```python
# src/app/modules/users/domain/entities.py
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.modules.users.domain.exceptions import UserAlreadyInactiveError
from app.shared.domain.value_objects import Email


@dataclass(slots=True)
class User:
    email: Email
    full_name: str
    hashed_password: str
    is_active: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def deactivate(self) -> None:
        if not self.is_active:
            raise UserAlreadyInactiveError(self.id)
        self.is_active = False
```

### 5.2 Interfaz de repositorio (en `domain`)

```python
# src/app/modules/users/domain/repositories.py
from abc import ABC, abstractmethod
from uuid import UUID

from app.modules.users.domain.entities import User
from app.shared.domain.value_objects import Email


class UserRepository(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: UUID) -> User | None: ...

    @abstractmethod
    async def get_by_email(self, email: Email) -> User | None: ...

    @abstractmethod
    async def add(self, user: User) -> None: ...
```

### 5.3 Modelo ORM (en `infrastructure`, SQLAlchemy 2.0)

```python
# src/app/shared/infrastructure/base_model.py
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class UUIDPrimaryKeyMixin:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
```

```python
# src/app/modules/users/infrastructure/models.py
from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.infrastructure.base_model import Base, TimestampMixin, UUIDPrimaryKeyMixin


class UserModel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(150))
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
```

### 5.4 Mapper y repositorio concreto

```python
# src/app/modules/users/infrastructure/mappers.py
from app.modules.users.domain.entities import User
from app.modules.users.infrastructure.models import UserModel
from app.shared.domain.value_objects import Email


class UserMapper:
    @staticmethod
    def to_entity(model: UserModel) -> User:
        return User(
            id=model.id,
            email=Email(model.email),
            full_name=model.full_name,
            hashed_password=model.hashed_password,
            is_active=model.is_active,
            created_at=model.created_at,
        )

    @staticmethod
    def to_model(entity: User) -> UserModel:
        return UserModel(
            id=entity.id,
            email=str(entity.email),
            full_name=entity.full_name,
            hashed_password=entity.hashed_password,
            is_active=entity.is_active,
        )
```

```python
# src/app/modules/users/infrastructure/repositories.py
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.domain.entities import User
from app.modules.users.domain.repositories import UserRepository
from app.modules.users.infrastructure.mappers import UserMapper
from app.modules.users.infrastructure.models import UserModel
from app.shared.domain.value_objects import Email


class SqlAlchemyUserRepository(UserRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: UUID) -> User | None:
        model = await self._session.get(UserModel, user_id)
        return UserMapper.to_entity(model) if model else None

    async def get_by_email(self, email: Email) -> User | None:
        stmt = select(UserModel).where(UserModel.email == str(email))
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return UserMapper.to_entity(model) if model else None

    async def add(self, user: User) -> None:
        self._session.add(UserMapper.to_model(user))
```

> Los repositorios **no** hacen `commit()`. El commit lo controla el Unit of Work.

### 5.5 Unit of Work

```python
# src/app/shared/application/unit_of_work.py
from abc import ABC, abstractmethod
from types import TracebackType
from typing import Self


class AbstractUnitOfWork(ABC):
    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc_type is not None:
            await self.rollback()

    @abstractmethod
    async def commit(self) -> None: ...

    @abstractmethod
    async def rollback(self) -> None: ...
```

### 5.6 Caso de uso (una clase = una acción)

```python
# src/app/modules/users/application/dtos.py
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CreateUserInput:
    email: str
    full_name: str
    password: str


@dataclass(frozen=True, slots=True)
class UserOutput:
    id: UUID
    email: str
    full_name: str
    is_active: bool
```

```python
# src/app/modules/users/application/use_cases/create_user.py
from typing import Protocol

from app.modules.users.application.dtos import CreateUserInput, UserOutput
from app.modules.users.domain.entities import User
from app.modules.users.domain.exceptions import EmailAlreadyRegisteredError
from app.modules.users.domain.repositories import UserRepository
from app.shared.application.unit_of_work import AbstractUnitOfWork
from app.shared.domain.value_objects import Email


class PasswordHasher(Protocol):
    def hash(self, raw: str) -> str: ...


class CreateUserUseCase:
    def __init__(
        self,
        repository: UserRepository,
        uow: AbstractUnitOfWork,
        hasher: PasswordHasher,
    ) -> None:
        self._repository = repository
        self._uow = uow
        self._hasher = hasher

    async def execute(self, data: CreateUserInput) -> UserOutput:
        email = Email(data.email)
        async with self._uow:
            if await self._repository.get_by_email(email):
                raise EmailAlreadyRegisteredError(str(email))

            user = User(
                email=email,
                full_name=data.full_name,
                hashed_password=self._hasher.hash(data.password),
            )
            await self._repository.add(user)
            await self._uow.commit()

        return UserOutput(
            id=user.id,
            email=str(user.email),
            full_name=user.full_name,
            is_active=user.is_active,
        )
```

### 5.7 Schemas Pydantic (en `presentation`)

```python
# src/app/modules/users/presentation/schemas.py
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    full_name: str
    is_active: bool
```

Reglas Pydantic:
- Usar **Pydantic v2** (`model_config`, `model_dump`, `model_validate`, `field_validator`). Prohibido `class Config`, `.dict()`, `.parse_obj()`, `@validator`.
- `extra="forbid"` en todos los requests.
- Nombres: `<Entidad><Accion>Request` / `<Entidad>Response`.
- Nunca devolver modelos ORM ni entidades directamente en un endpoint: siempre `response_model`.
- Nunca exponer campos sensibles (`hashed_password`, tokens) en un Response.

### 5.8 Inyección de dependencias y router

```python
# src/app/modules/users/presentation/dependencies.py
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import BcryptPasswordHasher
from app.modules.users.application.use_cases.create_user import CreateUserUseCase
from app.modules.users.infrastructure.repositories import SqlAlchemyUserRepository
from app.shared.infrastructure.database import get_session
from app.shared.infrastructure.unit_of_work import SqlAlchemyUnitOfWork

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_create_user_use_case(session: SessionDep) -> CreateUserUseCase:
    return CreateUserUseCase(
        repository=SqlAlchemyUserRepository(session),
        uow=SqlAlchemyUnitOfWork(session),
        hasher=BcryptPasswordHasher(),
    )
```

```python
# src/app/modules/users/presentation/router.py
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.modules.users.application.dtos import CreateUserInput
from app.modules.users.application.use_cases.create_user import CreateUserUseCase
from app.modules.users.presentation.dependencies import get_create_user_use_case
from app.modules.users.presentation.schemas import UserCreateRequest, UserResponse

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    body: UserCreateRequest,
    use_case: Annotated[CreateUserUseCase, Depends(get_create_user_use_case)],
) -> UserResponse:
    result = await use_case.execute(CreateUserInput(**body.model_dump()))
    return UserResponse.model_validate(result)
```

Reglas de routers:
- Los endpoints son **delgados**: validar → llamar caso de uso → mapear respuesta. Cero lógica de negocio, cero queries.
- Usar `Annotated[..., Depends(...)]`.
- Todos los endpoints son `async def`.
- Versionado: todos los routers se montan bajo `/api/v1` en `main.py`.

### 5.9 Manejo de errores

- El dominio lanza excepciones propias que heredan de `shared/domain/exceptions.py`:
  `DomainError` → `NotFoundError`, `ConflictError`, `ValidationError`, `PermissionDeniedError`.
- `core/exceptions.py` registra handlers que traducen cada tipo a su código HTTP (404, 409, 422, 403).
- Prohibido lanzar `HTTPException` fuera de `presentation/` o `core/`.
- Prohibido `except Exception: pass` o capturar excepciones sin re-lanzar o registrar.
- Formato de error uniforme:

```json
{ "error": { "code": "EMAIL_ALREADY_REGISTERED", "message": "El email ya está registrado", "details": {} } }
```

---

## 6. Base de datos y SQLAlchemy

```python
# src/app/shared/infrastructure/database.py
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

engine = create_async_engine(
    str(settings.database_url),
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_pre_ping=True,
)

SessionFactory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionFactory() as session:
        yield session
```

Reglas:
- Solo estilo **SQLAlchemy 2.0**: `Mapped[]`, `mapped_column()`, `select()`. Prohibido `session.query()` y `declarative_base()` legacy.
- Solo `AsyncSession` con `asyncpg`.
- Evitar N+1: usar `selectinload` / `joinedload` explícitamente.
- Prohibido SQL crudo con f-strings. Si se necesita SQL crudo, usar `text()` con parámetros ligados.
- Todo cambio de esquema pasa por **Alembic**. Prohibido `Base.metadata.create_all()` fuera de tests.
- Migraciones: `alembic revision --autogenerate -m "<modulo>: descripcion"`. Revisar siempre el archivo generado antes de aplicarlo.
- Fechas siempre con zona horaria (`DateTime(timezone=True)`), almacenadas en UTC.
- IDs: `UUID` por defecto.

---

## 7. Configuración

```python
# src/app/core/config.py
from functools import lru_cache

from pydantic import PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "backend"
    environment: str = "local"   # local | staging | production
    debug: bool = False

    database_url: PostgresDsn
    db_pool_size: int = 10
    db_max_overflow: int = 20

    jwt_secret: SecretStr
    jwt_expire_minutes: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


settings = get_settings()
```

- Toda configuración viene de variables de entorno. **Nunca** hardcodear credenciales, URLs ni secretos.
- `.env` nunca se sube al repo; `.env.example` sí, con todas las claves y valores ficticios.
- Secretos con `SecretStr`.

`.env.example`:

```env
ENVIRONMENT=local
DEBUG=true
POSTGRES_USER=app
POSTGRES_PASSWORD=app
POSTGRES_DB=app
DATABASE_URL=postgresql+asyncpg://app:app@db:5432/app
JWT_SECRET=change-me
```

---

## 8. Docker

### 8.1 `Dockerfile` (multi-stage, usuario no root)

```dockerfile
FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
RUN uv sync --frozen --no-dev

FROM python:3.12-slim AS runtime
RUN useradd --create-home --uid 1000 appuser
WORKDIR /app
COPY --from=builder --chown=appuser:appuser /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONPATH=/app/src
USER appuser
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### 8.2 `docker-compose.yml`

```yaml
services:
  api:
    build: .
    env_file: .env
    ports:
      - "8000:8000"
    depends_on:
      db:
        condition: service_healthy
    command: sh -c "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"

  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: ${POSTGRES_DB}
    volumes:
      - pg_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 5s
      timeout: 5s
      retries: 10

volumes:
  pg_data:
```

### 8.3 `docker-compose.override.yml` (solo desarrollo)

```yaml
services:
  api:
    volumes:
      - ./src:/app/src
    command: sh -c "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
  db:
    ports:
      - "5432:5432"
```

Reglas Docker:
- Imagen base `slim`, multi-stage, usuario no root.
- La API espera a la DB con `healthcheck` + `depends_on: condition: service_healthy`.
- Las migraciones corren al arrancar (o en un servicio `migrate` separado en producción).
- `.dockerignore` excluye `.env`, `.git`, `.venv`, `__pycache__`, `tests/`.

---

## 9. Principios SOLID aplicados

| Principio | Cómo se aplica aquí | Señal de violación |
|-----------|---------------------|--------------------|
| **S** — Responsabilidad única | Un caso de uso por clase/archivo. Routers solo HTTP. Repositorios solo persistencia. Mappers solo conversión. | Un caso de uso con más de un método público `execute`; un router con queries. |
| **O** — Abierto/Cerrado | Nuevos comportamientos = nuevas clases que implementan interfaces (p. ej. otro `PasswordHasher`, otro `NotificationSender`). | Agregar `if provider == "x"` dentro de lógica existente. |
| **L** — Sustitución de Liskov | Cualquier implementación de `UserRepository` (SQLAlchemy, en memoria para tests) es intercambiable sin cambiar el caso de uso. | Implementaciones que lanzan `NotImplementedError` o cambian el tipo de retorno. |
| **I** — Segregación de interfaces | Interfaces pequeñas y específicas; usar `Protocol` para dependencias puntuales. | Un repositorio "genérico" con 20 métodos que nadie usa completos. |
| **D** — Inversión de dependencias | Los casos de uso dependen de abstracciones (`ABC`/`Protocol`) inyectadas por constructor; el cableado concreto vive en `presentation/dependencies.py`. | `application/` importando `infrastructure/` o instanciando `AsyncSession`. |

---

## 10. DRY, KISS, YAGNI

- **DRY:** lógica repetida 2+ veces en un módulo se extrae a una función/clase del mismo módulo. Repetida en 2+ módulos → `shared/`. Mixins de modelo (`id`, `timestamps`) y `BaseRepository` viven en `shared/infrastructure`.
- **No confundir DRY con acoplamiento:** dos schemas que hoy se parecen pero representan conceptos distintos (p. ej. `UserCreateRequest` vs `UserUpdateRequest`) **no** se unifican.
- **KISS:** la solución más simple que cumpla la arquitectura. No agregar capas extra (factories de factories, buses genéricos) sin necesidad real.
- **YAGNI:** no crear endpoints, campos, módulos ni abstracciones "por si acaso".

---

## 11. Clean Code y convenciones

### Nombres
| Elemento | Convención | Ejemplo |
|----------|------------|---------|
| Módulos/carpetas/archivos | `snake_case`, módulos en plural | `users`, `order_items` |
| Clases | `PascalCase` | `CreateUserUseCase` |
| Funciones/variables | `snake_case`, verbos para funciones | `get_by_email` |
| Constantes | `UPPER_SNAKE_CASE` | `MAX_PAGE_SIZE` |
| Interfaces de repo | `<Entidad>Repository` | `UserRepository` |
| Implementaciones | `SqlAlchemy<Entidad>Repository` | `SqlAlchemyUserRepository` |
| Modelos ORM | `<Entidad>Model` | `UserModel` |
| Casos de uso | `<Verbo><Entidad>UseCase` | `DeactivateUserUseCase` |
| Excepciones | `<Descripción>Error` | `EmailAlreadyRegisteredError` |
| Tablas | `snake_case` plural | `users` |

### Reglas
- Type hints **en todo** (parámetros y retornos). `mypy --strict` debe pasar.
- Funciones de máximo ~20 líneas; máximo 3–4 parámetros (si hay más, usar un DTO).
- Sin números ni strings mágicos: usar constantes o `Enum`.
- Sin código comentado ni `print()`; usar `logging` (`core/logging.py`).
- Comentarios explican el **por qué**, no el qué. Docstrings en casos de uso e interfaces públicas.
- Retornos tempranos en lugar de `if` anidados.
- Imports absolutos desde `app.` (prohibido `from ..`).
- Sin `import *`.

---

## 12. Testing

| Tipo | Ubicación | Qué prueba | Dependencias |
|------|-----------|------------|--------------|
| Unit | `tests/unit/` | Entidades, value objects, casos de uso | Repositorios **en memoria** / fakes. Sin DB. |
| Integration | `tests/integration/` | Repositorios, mappers, migraciones | Postgres real en Docker (o testcontainers) |
| E2E | `tests/e2e/` | Endpoints completos | `httpx.AsyncClient` + `ASGITransport` + DB de test |

Reglas:
- Cobertura mínima **80 %** (`pytest --cov=app --cov-fail-under=80`).
- Todo caso de uso nuevo lleva al menos un test unitario de camino feliz y uno de error.
- Todo endpoint nuevo lleva al menos un test e2e.
- Patrón **Arrange / Act / Assert**. Nombre: `test_<accion>_<condicion>_<resultado>`.
- Cada test es independiente: transacción con rollback o DB limpia por test.

---

## 13. Validación automática de la estructura y la arquitectura

### 13.1 Contratos de imports (`pyproject.toml`)

```toml
[tool.importlinter]
root_package = "app"

[[tool.importlinter.contracts]]
name = "Capas de Clean Architecture por módulo"
type = "layers"
layers = ["presentation", "infrastructure", "application", "domain"]
containers = ["app.modules.users"]   # agregar cada módulo nuevo aquí

[[tool.importlinter.contracts]]
name = "El dominio no depende de frameworks"
type = "forbidden"
source_modules = ["app.modules.users.domain", "app.shared.domain"]
forbidden_modules = ["fastapi", "sqlalchemy", "pydantic"]

[[tool.importlinter.contracts]]
name = "La aplicación no depende de frameworks"
type = "forbidden"
source_modules = ["app.modules.users.application", "app.shared.application"]
forbidden_modules = ["fastapi", "sqlalchemy"]

[[tool.importlinter.contracts]]
name = "Módulos independientes (solo vía public_api)"
type = "independence"
modules = ["app.modules.users", "app.modules.products"]
ignore_imports = ["app.modules.* -> app.modules.*.public_api"]
```

### 13.2 Ruff y mypy (`pyproject.toml`)

```toml
[tool.ruff]
line-length = 100
target-version = "py312"
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "W", "I", "N", "UP", "B", "A", "C4", "SIM", "RET", "ARG", "PL", "RUF", "ASYNC", "S", "T20", "TID", "FAST"]
ignore = ["PLR0913"]

[tool.ruff.lint.flake8-tidy-imports]
ban-relative-imports = "all"

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101", "PLR2004"]

[tool.mypy]
strict = true
plugins = ["pydantic.mypy"]
mypy_path = "src"

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
pythonpath = ["src"]
```

### 13.3 Script de estructura (`scripts/validate_structure.py`)

```python
"""Valida que cada módulo cumpla la estructura definida en AGENTS.md."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "app"

REQUIRED_ROOT = [
    "AGENTS.md", "pyproject.toml", "Dockerfile", "docker-compose.yml",
    ".env.example", "alembic.ini", "migrations/env.py",
]
REQUIRED_APP = ["main.py", "core/config.py", "shared/domain", "shared/application",
                "shared/infrastructure/database.py", "modules"]
REQUIRED_MODULE = [
    "domain/entities.py", "domain/repositories.py", "domain/exceptions.py",
    "application/dtos.py", "application/use_cases",
    "infrastructure/models.py", "infrastructure/repositories.py", "infrastructure/mappers.py",
    "presentation/router.py", "presentation/schemas.py", "presentation/dependencies.py",
    "public_api.py",
]


def missing(base: Path, items: list[str]) -> list[str]:
    return [str(base / item) for item in items if not (base / item).exists()]


def main() -> int:
    errors = missing(ROOT, REQUIRED_ROOT) + missing(APP, REQUIRED_APP)
    modules_dir = APP / "modules"
    if modules_dir.exists():
        for module in sorted(p for p in modules_dir.iterdir() if p.is_dir() and not p.name.startswith("_")):
            errors += missing(module, REQUIRED_MODULE)
            if not (ROOT / "tests" / "unit" / "modules" / module.name).exists():
                errors.append(f"tests/unit/modules/{module.name} (faltan tests unitarios)")
    if errors:
        print("❌ Estructura inválida. Falta:")
        for err in errors:
            print(f"  - {err}")
        return 1
    print("✅ Estructura válida según AGENTS.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

### 13.4 `Makefile`

```makefile
.PHONY: up down logs migrate revision lint format typecheck arch structure test check

up:            ; docker compose up -d --build
down:          ; docker compose down
logs:          ; docker compose logs -f api
migrate:       ; docker compose exec api alembic upgrade head
revision:      ; docker compose exec api alembic revision --autogenerate -m "$(m)"
lint:          ; uv run ruff check .
format:        ; uv run ruff format . && uv run ruff check --fix .
typecheck:     ; uv run mypy src
arch:          ; uv run lint-imports
structure:     ; uv run python scripts/validate_structure.py
test:          ; uv run pytest --cov=app --cov-fail-under=80

check: structure lint typecheck arch test   ## ejecutar SIEMPRE antes de un commit/PR
```

---

## 14. Flujo de trabajo para agentes de IA

Cuando se te pida una nueva funcionalidad:

1. **Identifica el módulo** (bounded context) al que pertenece. Si no existe, créalo completo según §2.1.
2. **Empieza por el dominio:** entidad / value objects / excepciones / interfaz de repositorio.
3. **Caso de uso** en `application/use_cases/` con sus DTOs.
4. **Infraestructura:** modelo ORM, mapper, repositorio concreto, migración Alembic.
5. **Presentación:** schemas Pydantic, dependencia en `dependencies.py`, endpoint en `router.py`.
6. **Tests:** unitarios (caso de uso con fakes) + e2e (endpoint).
7. **Ejecuta `make check`** y corrige todo hasta que pase.
8. Resume los archivos creados/modificados y cualquier decisión que se desvíe de este documento.

**Nunca:**
- Poner lógica de negocio en routers, schemas o modelos ORM.
- Importar SQLAlchemy, FastAPI o Pydantic dentro de `domain/`.
- Importar internals de otro módulo (solo `public_api.py`).
- Hacer `commit()` dentro de un repositorio.
- Modificar migraciones ya aplicadas; crear una nueva.
- Hardcodear secretos o URLs.
- Desactivar reglas de lint/mypy (`# noqa`, `# type: ignore`) sin un comentario que justifique por qué.
- Agregar dependencias sin justificarlo en el resumen.

---

## 15. Checklist de revisión (Definition of Done)

Antes de dar una tarea por terminada, verificar **todo**:

**Estructura**
- [ ] El módulo tiene las 4 capas y `public_api.py`.
- [ ] `make structure` pasa.

**Arquitectura**
- [ ] `domain/` no importa FastAPI, SQLAlchemy ni Pydantic.
- [ ] `application/` no importa `infrastructure/` ni `presentation/`.
- [ ] No hay imports entre internals de módulos distintos.
- [ ] `make arch` (import-linter) pasa.

**Código**
- [ ] Un caso de uso por archivo, inyectado por constructor.
- [ ] Endpoints delgados con `response_model` y `status_code` explícito.
- [ ] Schemas Pydantic v2 con `extra="forbid"` en requests.
- [ ] Sin datos sensibles en responses.
- [ ] Type hints completos; `make typecheck` pasa.
- [ ] `make lint` pasa sin warnings.
- [ ] Sin duplicación evidente (DRY) y sin abstracciones innecesarias (YAGNI).

**Base de datos**
- [ ] Cambios de esquema con migración Alembic revisada.
- [ ] Queries con SQLAlchemy 2.0 (`select()`), sin N+1.
- [ ] Commit controlado por Unit of Work.

**Docker y configuración**
- [ ] `docker compose up --build` levanta API y DB sin errores.
- [ ] Nuevas variables agregadas a `.env.example`.

**Tests**
- [ ] Tests unitarios y e2e de lo nuevo.
- [ ] `make test` pasa con cobertura ≥ 80 %.
