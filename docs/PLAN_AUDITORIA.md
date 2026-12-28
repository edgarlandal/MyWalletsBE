# Plan de corrección de la auditoría

Auditoría del 27 de diciembre de 2026. Última actualización: 27 de diciembre de 2026.
Los números entre paréntesis identifican el hallazgo.

**Regla:** las fases 0 a 4 no cambian reglas de negocio. Lo que sí cambia una regla está en la fase 5.

## Estado

| Fase | Rama | Estado |
|---|---|---|
| 0. Preparación | `audit-fixes` | Terminada |
| 1. Dinero | `audit-fixes` | Terminada |
| 2. Seguridad | `audit-fixes-fase-2` | Terminada |
| 3. Errores claros | `audit-fixes-fase-3` | Terminada |
| 4. Rendimiento y limpieza | `audit-fixes-fase-4` | Terminada; falta ver CI en GitHub |
| 5. Cambios de reglas | `audit-fixes-fase-5` | Terminada y migrada en la base local, con commit |
| 6. Reintentos y registro | `audit-fixes-fase-5` | Terminada, migrada en la base local, pendiente de commit |

Cada rama parte de la anterior, así que deben fusionarse en orden.

## Cómo trabajar cada paso

1. Crear la rama de la fase desde la anterior, con los cambios previos ya guardados.
2. Escribir un test que falle por el problema.
3. Corregir con el cambio más pequeño posible.
4. Ejecutar todos los checks (`make check` o los comandos de abajo).
5. Actualizar este documento.

Sin `make`, en PowerShell:

```powershell
docker compose --profile test up -d --wait test-db
$env:TEST_DATABASE_URL = "postgresql+psycopg://test:test@127.0.0.1:55432/test"
uv run python scripts/validate_structure.py
uv run ruff check .
uv run mypy src
uv run lint-imports
uv run pytest --cov=app --cov-fail-under=80
docker compose --profile test rm -sf test-db
```

Usa `127.0.0.1` y no `localhost`: en Windows, `localhost` puede tardar 2 segundos por conexión y ocultar errores de concurrencia. Sin `TEST_DATABASE_URL`, las pruebas con PostgreSQL se omiten.

## Fase 0. Preparación

- [x] Respaldar la base local fuera del repositorio.
- [x] Fijar la fecha en los tests e2e (12).
- [x] Agregar `test-db`, un PostgreSQL desechable para tests (13).
- [x] Cubrir abonos, anulaciones y ediciones con tests antes de tocar el código.

## Fase 1. Dinero

- [x] Bloquear la cuenta al crear movimientos, conciliar y editar (1).
- [x] Reflejar el saldo a favor en cuanto se registra un sobrepago (2).

## Fase 2. Seguridad

- [x] Limitar el puerto de PostgreSQL a `127.0.0.1` y cambiar su contraseña local (8).
- [x] Rechazar secretos JWT de ejemplo o menores de 32 bytes (7).
- [x] Limitar los intentos de login: 5 por correo e IP y 50 por IP cada 15 minutos; responde 429 (6).
- [x] Igualar el trabajo del login exista o no el correo (6).

En otros equipos o servidores hay que rotar las credenciales aparte: `.env` no se comparte. En una base existente también se debe ejecutar `ALTER USER`.

## Fase 3. Errores claros

- [x] Responder 422 a zonas horarias inválidas, `status: null`, fechas demasiado lejanas, montos fuera de rango y texto con carácter nulo (10).
- [x] Limitar la nota de conciliación a 189 caracteres, lo que cabe junto al saldo anterior (10).
- [x] Responder 409 a registros duplicados simultáneos (11).
- [x] Devolver la misma deuda a altas simultáneas con la misma `Idempotency-Key` (11).
- [x] Usar el mismo `request_id` en el cuerpo del error y en `X-Request-ID` (20).
- [x] Responder 401, y no 500, a un `X-Service-Token` con caracteres no ASCII.

## Fase 4. Rendimiento y limpieza

- [x] Reducir las consultas al listar deudas sin cambiar la respuesta JSON (17): de 3 por deuda a 1, y sin bloquearlas. Los ciclos de una deuda se leen en una sola.
- [x] Borrar código sin uso (19). `installment_plans` estaba vacía en la base local. Se quitó la lógica MSI; se conservan la tabla, la columna y `installment_plan_id` en la respuesta.
- [x] Actualizar README y `ARQUITECTURA.md` (20).
- [x] Agregar CI con los mismos checks (12). Se activa al subir la rama a GitHub.
- [x] Dividir `liabilities/infrastructure/repositories.py` sin cambiar su comportamiento (18).

**Terminada cuando:** los tests existentes pasan sin modificarse.

## Fase 5. Cambios de reglas

- [x] **Saldo a favor (3).** El inicial se conserva en `debts.initial_credit_balance`. Anular o bajar un pago cuyo excedente ya se usó responde 409 hasta anular esa aplicación.
- [x] **Aplicaciones de saldo a favor (4).** Solo se pueden anular; editarlas responde 409.
- [x] **Cambio de contraseña (5).** Pide `current_password` (422 si no coincide, 429 al sexto intento) y cierra las otras sesiones; la actual sigue abierta.
- [x] **Préstamos sin día de corte (9).** `next_due_date` se puede editar. Si ya pasó y queda saldo, la deuda aparece vencida (`overdue`) hasta mover la fecha.
- [x] **Archivadas y liquidadas (14).** Una deuda archivada no acepta abonos ni aplicaciones, y anular un pago ya no la reactiva. Solo se liquida con saldo 0; subir el saldo la reactiva.
- [x] **Recordatorios (15).** El servicio `reminders` de Docker Compose los genera cada hora, sin duplicarlos. Los pospuestos no se listan hasta su fecha.
- [x] **Atrasos anteriores (16).** `overdue_cycles` y el resumen los muestran hasta cubrir el mínimo. Cuentan los abonos de ese ciclo y de los siguientes, porque el abono normal va al ciclo vigente.
- [x] **Ajustes y campos (20).** El saldo de una cuenta solo se ajusta con `balance-adjustments`; `POST /transactions` ya no acepta `adjustment`. Las deudas devuelven todos los campos capturados y los pagos, su `void_reason`.

**Al desplegar:**

1. Aplicar la migración `0008_credit_and_sessions` antes de usar este código; el contenedor `api` lo hace al reconstruirse.
2. Definir `INTERNAL_SERVICE_TOKEN`; sin él no se generan recordatorios.
3. Publicar a la vez el frontend con el campo "Contraseña actual" y sin la opción "Ajuste" en movimientos.

## Fase 6. Reintentos y registro

Pedida por el plan del frontend.

- [x] Aceptar `Idempotency-Key` al crear cuentas, movimientos, ajustes, planes, "me deben" y sus abonos. Reintentar con la misma clave devuelve la primera respuesta; usarla con otros datos responde 409. Es opcional: sin ella, cada solicitud cuenta.
- [x] Limitar los registros a 20 por IP cada 15 minutos; responde 429.

**Al desplegar:** aplicar la migración `0009_idempotency_keys` antes de que el frontend envíe la clave.

## Pendientes fuera de las fases

- [x] Revisar en modo de solo lectura los saldos que pudieron dañarse antes de la fase 1. Las cuentas cuadran desde su última conciliación.
- [ ] Decidir si se corrige la deuda local `4d05f050`: tiene un excedente de 1,574.31 que no aparece como saldo a favor.
- [ ] Comprobar en el frontend los errores 409, 422 y 429, y el límite de 189 caracteres en la nota.
- [ ] Quitar la opción MSI (`installment`) del formulario de abonos del frontend: la API ya la rechazaba (409) y ahora responde 422.
- [ ] Reenviar la IP del cliente desde el frontend (`X-Forwarded-For`) y definir `FORWARDED_ALLOW_IPS`. Hoy el proxy del frontend no la envía, así que todos sus usuarios comparten los límites por IP.
- [ ] Mover los contadores de login a un almacén compartido si se usan varios procesos.
