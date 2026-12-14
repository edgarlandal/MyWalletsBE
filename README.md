# MyWallets API

Backend inicial para finanzas personales, basado en los requerimientos del archivo `requerimientos_backend_finanzas_personales_actualizado (1).md`.

## Alcance implementado

- API FastAPI versionada y documentación OpenAPI en `/docs`.
- Registro, inicio de sesión con access JWT de vida corta y perfil del usuario.
- Contraseñas con Argon2id; identificadores UUID y separación de datos por usuario.
- Cuentas MXN, actualización manual conciliada de saldo y movimientos manuales paginados.
- Estimación de rendimiento nominal simple y tasa efectiva anual compuesta, con `Decimal`.
- Resumen inicial, readiness/liveness, SQLAlchemy 2, Alembic y Docker Compose con PostgreSQL.

## Inicio local

1. Copia `.env.example` a `.env` y configura `JWT_SECRET_KEY` con un secreto aleatorio de al menos 32 bytes.
2. Ejecuta `docker compose up --build -d`.
3. La API queda en `http://localhost:8000`; OpenAPI en `/docs`.

Para migraciones, ejecuta `docker compose exec api alembic upgrade head`. El arranque local en `APP_ENV=development` también crea las tablas como comodidad; producción debe aplicar migraciones explícitamente. Para desarrollo sin Docker, instala `pip install -e '.[dev]'`, configura `DATABASE_URL` y ejecuta `uvicorn app.main:app --reload`.

## Rutas disponibles

- `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`
- `GET|POST /api/v1/accounts`
- `PATCH /api/v1/accounts/{id}` para actualizar nombre, tipo, tasa y estado de archivo
- `POST /api/v1/accounts/{id}/balance-adjustments`
- `GET /api/v1/accounts/{id}/yield?days=30`
- `GET|POST /api/v1/transactions`
- `GET /api/v1/dashboard/summary`

## Decisiones financieras

Las tasas se expresan como fracción decimal (por ejemplo `0.10` equivale a 10% anual). El cálculo nominal usa `saldo × tasa × días / 365`; EA usa capitalización compuesta. La proyección se etiqueta como estimada. Los ajustes guardan una traza con saldo previo y motivo. Los pagos, transferencias entre cuentas, tarjetas, préstamos y cálculos contractuales requieren modelado contable adicional antes de considerarse operativos.

## Seguridad y límites actuales

El MVP usa JWT bearer y Argon2id. Para despliegue público hacen falta verificación de correo, refresh rotatorio y revocable, recuperación de contraseña, rate limiting, TLS, gestión externa de secretos, auditoría completa y política de exportación/eliminación. No se guardan credenciales bancarias ni números completos de tarjetas.

## Calidad

Dependencias de desarrollo: `pip install -e '.[dev]'`; formateo/lint: `ruff check .` y `ruff format .`; pruebas: `pytest`. La validación en PostgreSQL requiere el servicio `db` activo.
