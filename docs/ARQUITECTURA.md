# Arquitectura de MyWallets API

## Resumen

El proyecto sigue Clean Architecture dentro de un monolito modular. FastAPI/SQLAlchemy/PostgreSQL son adaptadores externos; reglas de aplicación y dominio permanecen organizadas por módulo (`identity`, `finance`, `liabilities`), cada uno con capas `domain`, `application`, `infrastructure` y `presentation`, y un `public_api.py` como único punto de acceso para los demás módulos (ver `AGENTS.md`). El sistema usa persistencia síncrona para reducir complejidad operativa del MVP (desviación consciente de AGENTS.md, que pide async).

```text
Cliente HTTP
    ↓
Presentation (routers, Pydantic, autenticación)
    ↓
Application (servicios/casos de uso)
    ↓
Domain (Decimal, reglas financieras)
    ↑
Infrastructure (SQLAlchemy, PostgreSQL, JWT/Argon2)
```

La implementación actual tiene una separación inicial por módulos, pero aún no encapsula todos los puertos y repositorios en abstracciones de aplicación; conviene introducirlos cuando haya múltiples adaptadores o necesidades reales de sustitución.

## Límites de módulos

- **Identity:** usuario, registro, autenticación y principal autenticado.
- **Finance:** cuentas, movimientos, conciliación manual y proyección de rendimiento.
- **Liabilities (Deudas):** tarjetas y préstamos, ciclos de corte y pago, abonos sueltos y recordatorios.
- **Monthly payments (Pagos mensuales):** planes mes a mes por deuda (manual, compra a meses, diferido), vista por meses y pago de mensualidades. Ajusta la deuda total vía `liabilities/public_api.py` y descuenta de cuentas vía `finance/public_api.py` en la misma transacción. Las mensualidades se marcan solo aquí; el pago de ciclo de Deudas es para abonos sueltos (usar ambos descuenta dos veces). Reemplaza el antiguo `/cards/{id}/installment-plans`; la tabla `installment_plans` se conserva porque `debt_payments.installment_plan_id` la referencia.
- **Core:** configuración, seguridad criptográfica y sesión de base de datos.
- **Presentation:** validación de entrada, HTTP y serialización; no debe alojar reglas contables.

La propiedad de los datos se aplica con `user_id` en consultas de cuentas y movimientos; nunca se acepta el dueño desde el cuerpo de una solicitud.

## Ventajas

- Un solo despliegue y una sola base facilitan el MVP.
- Módulos por capacidad de negocio reducen acoplamiento y permiten crecer sin microservicios prematuros.
- UUID, filtros por usuario e índices hacen explícita la separación de datos.
- `Decimal` evita errores binarios de punto flotante en dinero y tasas.
- La estimación financiera es determinista y devuelve sus supuestos básicos.
- FastAPI genera OpenAPI, y PostgreSQL/Alembic permiten evolución controlada del esquema.

## Costos y contras

- Un monolito concentra despliegue y escalamiento; una falla del proceso afecta todas las funciones.
- Separar módulos exige disciplina: imports cruzados pueden erosionar sus límites.
- El cálculo de tasa nominal/EA cubre únicamente casos simples; no modela tramos, topes, calendarios contractuales, impuestos ni cambios históricos.
- JWT actual no implementa sesiones rotatorias, revocación ni verificación de correo; no es suficiente para producción pública.
- El arranque síncrono es sencillo, pero carga de I/O alta podría requerir medir pool, consultas y capacidad antes de escalar.
- El resumen agrega en memoria cuentas del usuario; debe pasar a agregación SQL cuando crezca el volumen.

## Reglas de integridad financiera

- MXN es la única moneda funcional inicial; conservar moneda explícita para expansión.
- No usar `float` para dinero/tasas.
- Compra, pago de tarjeta y transferencia requieren asientos enlazados que preserven el balance consolidado y eviten doble conteo.
- Una conciliación manual registra el saldo conocido y el motivo, y no debe convertirse en ingreso/gasto.
- Rendimiento proyectado no equivale a interés abonado; los snapshots deben conservar fórmula, saldo, tasa, intervalo, base de días y redondeo.
- No estimar condiciones contractuales exactas de tarjetas o préstamos sin datos suficientes.

## Riesgos de la versión inicial

1. La mutación de cuenta y alta del movimiento usan una sesión transaccional SQLAlchemy, pero requieren ampliar validaciones y auditoría para editar/anular movimientos y recalcular balances.
2. Ajuste manual está representado como tipo de movimiento; un modelo dedicado de conciliación evitaría confundir saldo absoluto con delta.
3. No hay manejo de idempotencia, doble asiento ni transferencias entre cuentas.
4. El esquema solo cambia vía Alembic (`migrations/`); no se usa `create_all` fuera de tests.
5. Los valores JWT por defecto son para desarrollo; desplegar requiere secreto externo aleatorio y HTTPS.

## Evolución recomendada

### Prioridad inmediata para endurecer el MVP

- Tests unitarios de fórmulas, API y aislamiento multiusuario; pruebas de integración contra PostgreSQL.
- Migración inicial generada/revisada con Alembic, CI para Ruff, mypy y pytest.
- Refresh token opaco rotatorio persistido como hash, revocación de sesión, verificación y recuperación de correo.
- Auditoría append-only y modelo independiente para balance reportado/calculado/conciliado.
- Idempotencia y libro de doble entrada antes de transferencias, pagos o anulaciones.

### Funciones de negocio por etapas

- Instituciones y tipos de producto como catálogos editables; tarjetas y deudas con calendarios y supuestos visibles.
- Reglas de rendimiento versionadas, rangos, topes, vigencias, retenciones configurables y snapshots reproducibles.
- Presupuestos, metas, recordatorios y analítica con agregaciones SQL.
- Exportación CSV y luego importación con previsualización y detección de duplicados.
- Adaptadores externos de Open Finance solo tras validar cobertura, contratos y consentimiento.

### Operación

- Logs JSON con request ID sin datos financieros sensibles, métricas y alertas.
- Backups cifrados y ejercicios de restauración, TLS y rotación de secretos.
- Rate limiting (Redis u otra capa) para autenticación antes de exposición pública. Redis es opcional y nunca debe ser fuente de verdad financiera.
- Añadir colas/workers únicamente cuando existan cálculos programados o notificaciones con volumen medido.

## Criterio para evaluar microservicios

Mantener el monolito modular mientras equipo, escala y límites de despliegue lo permitan. Extraer un módulo solo cuando haya propiedad de equipo independiente, perfiles de carga distintos o aislamiento operativo que lo justifique; mantener contratos/eventos explícitos para facilitar esa transición.
