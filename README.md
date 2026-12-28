# MyWallets API

Backend inicial para finanzas personales, basado en los requerimientos del archivo `requerimientos_backend_finanzas_personales_actualizado (1).md`.

## Alcance implementado

- API FastAPI versionada y documentación OpenAPI en `/docs`.
- Registro, inicio y cierre de sesión con access JWT de vida corta, cambio de contraseña y perfil del usuario.
- Contraseñas con Argon2id; identificadores UUID y separación de datos por usuario.
- Cuentas MXN, actualización manual conciliada de saldo y movimientos manuales paginados.
- Estimación de rendimiento nominal simple y tasa efectiva anual compuesta, con `Decimal`.
- Tarjetas y préstamos con ciclos de corte y pago, abonos, saldo a favor, amortización y recordatorios.
- Pagos mensuales por deuda (manual, compra a meses y diferido) con calendario por mes.
- Me deben: lo que otras personas le deben al usuario y sus abonos.
- Resumen inicial, readiness/liveness, SQLAlchemy 2, Alembic y Docker Compose con PostgreSQL.

## Inicio local

1. Copia `.env.example` a `.env` y configura `JWT_SECRET_KEY` con un secreto aleatorio (`python -c "import secrets; print(secrets.token_urlsafe(48))"`); la API no arranca con el valor de ejemplo. Cambia también `POSTGRES_PASSWORD` y la contraseña dentro de `DATABASE_URL`: deben coincidir.
2. Ejecuta `docker compose up --build -d`.
3. La API queda en `http://localhost:8000`; OpenAPI en `/docs`.

El contenedor `api` aplica `alembic upgrade head` al arrancar (`make migrate` para re-aplicar). El servicio `reminders` genera los recordatorios cada hora y necesita `INTERNAL_SERVICE_TOKEN` en `.env`. Para desarrollo sin Docker: `uv sync`, copia `.env.example` a `.env` con `DATABASE_URL` apuntando a `localhost`, `uv run alembic upgrade head` y `uv run uvicorn app.main:app --reload --app-dir src`.

## Rutas disponibles

Todas bajo `/api/v1`; el detalle de cada una está en `/docs`.

- **Sesión:** `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `POST /auth/change-password`, `GET /auth/me`
- **Cuentas:** `GET|POST /accounts`, `PATCH /accounts/{id}`, `POST /accounts/{id}/balance-adjustments`, `GET /accounts/{id}/yield?days=30`
- **Movimientos y resumen:** `GET|POST /transactions`, `GET /dashboard/summary`
- **Tarjetas y deudas:** `GET|POST /cards` y `/debts`, `GET|PATCH /{id}`, `POST /{id}/archive`, `GET /{id}/cycles`, `GET /{id}/cycles/current`, `GET|POST /{id}/payments`, `PATCH /{id}/payments/{payment_id}`, `POST /{id}/payments/{payment_id}/void`, `POST /{id}/credit-balance/apply`, `GET /{id}/payment-calendar`, `GET|PUT /{id}/reminder-settings`
- **Solo tarjetas:** `PUT /cards/{id}/cycles/{cycle_id}/statement`
- **Solo deudas:** `GET /debts/summary`, `GET /debts/{id}/amortization`
- **Avisos:** `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/{id}/snooze`; `POST /internal/notifications/generate` los genera y exige `X-Service-Token`
- **Pagos mensuales** (`/monthly-payments`): `POST /plans/manual`, `/plans/purchase` y `/plans/deferral`, `GET /plans`, `GET|DELETE /plans/{id}`, `PATCH /installments/{id}`, `POST|DELETE /installments/{id}/payment`, `POST /debts/{id}/months/{month}/payment`, `GET /calendar`
- **Me deben:** `GET|POST /receivables`, `POST /receivables/{id}/payments`, `DELETE /receivables/{id}`

Las altas aceptan el encabezado `Idempotency-Key` (8 a 128 caracteres) para reintentar sin duplicar; en deudas y sus abonos es obligatorio.

Fuera de `/api/v1`: `GET /health/live` y `GET /health/ready`.

## Decisiones financieras

Las tasas se expresan como fracción decimal (por ejemplo `0.10` equivale a 10% anual). El cálculo nominal usa `saldo × tasa × días / 365`; EA usa capitalización compuesta. La proyección se etiqueta como estimada. Los ajustes guardan una traza con saldo previo y motivo. Las transferencias entre cuentas y los cálculos contractuales requieren modelado contable adicional antes de considerarse operativos.

## Seguridad y límites actuales

El MVP usa JWT bearer y Argon2id. Para despliegue público hace falta resolver los pendientes de `docs/PLAN_AUDITORIA.md`, además de verificación de correo, refresh rotatorio y revocable, recuperación de contraseña, TLS, gestión externa de secretos, auditoría completa y política de exportación/eliminación. El login y el cambio de contraseña permiten 5 fallos por correo e IP (50 por IP) cada 15 minutos; los contadores viven en cada proceso, y tras un proxy hay que definir `FORWARDED_ALLOW_IPS`. No se guardan credenciales bancarias ni números completos de tarjetas.

## Calidad

Dependencias de desarrollo: `uv sync`; antes de cada commit ejecuta `make check` (estructura, ruff, mypy, import-linter y pytest con cobertura). `make test` levanta `test-db`, un PostgreSQL desechable, para las pruebas de bloqueos. Sin `make`: `docker compose --profile test up -d --wait test-db`, define `TEST_DATABASE_URL=postgresql+psycopg://test:test@127.0.0.1:55432/test` y ejecuta `uv run pytest`; sin esa variable esas pruebas se omiten. GitHub Actions (`.github/workflows/ci.yml`) ejecuta los mismos checks en cada pull request y en `main`.
