# Documento de requerimientos — Plataforma de Finanzas Personales

**Versión:** 1.0  
**Fecha:** 8 de diciembre de 2026  
**Tipo de documento:** Requerimientos funcionales, no funcionales y arquitectura técnica  
**Estado:** Propuesta inicial para iniciar desarrollo

---

## 1. Visión del producto

Construir una API backend para administrar las finanzas personales de uno o varios usuarios. La plataforma funcionará como un libro de control financiero personal, similar a un Excel dinámico. El usuario capturará manualmente sus compras, ingresos, pagos, transferencias y ajustes; el sistema organizará esos datos y calculará automáticamente saldos derivados, gastos, deudas, flujo de efectivo y rendimientos estimados.

La moneda principal del MVP será MXN. El usuario podrá actualizar manualmente el saldo y las tasas de sus cuentas cuando lo necesite; a partir de esos datos, el sistema calculará rendimientos diarios, por periodo mensual y anuales. En fases futuras podrá agregarse importación de archivos, pero la captura manual será el flujo principal y no se dependerá de conexiones bancarias.

### 1.1 Objetivos

- Centralizar la información financiera personal.
- Dar visibilidad de activos, pasivos, flujo de efectivo y patrimonio neto.
- Anticipar fechas de pago y vencimientos.
- Calcular intereses y rendimientos de manera transparente y reproducible.
- Permitir agregar nuevos bancos, emisores, tipos de cuenta y productos sin modificar el esquema por cada institución.
- Mantener una arquitectura modular, testeable y preparada para crecer.
- Usar captura manual como mecanismo principal y suficiente para el MVP.
- Calcular rendimientos automáticamente a partir del saldo y las tasas configuradas; permitir que el usuario actualice manualmente esos datos de entrada.
- Usar MXN como moneda principal y obligatoria del MVP; diseñar el modelo para admitir otras monedas en una fase posterior.

### 1.2 Fuera del alcance inicial

- Ejecutar transferencias o pagos desde la plataforma.
- Almacenar credenciales de banca electrónica.
- Guardar números completos de tarjetas, CVV, NIP o contraseñas bancarias.
- Ofrecer asesoría financiera regulada, intermediación o custodia de fondos.
- Garantizar rendimientos futuros. Todo rendimiento calculado será una estimación basada en reglas y datos capturados.

---

## 2. Principios de arquitectura

### 2.1 Estilo arquitectónico

**Clean Architecture + Modular Monolith.**

La aplicación se desplegará inicialmente como un solo backend, un solo artefacto y una base PostgreSQL. Internamente estará dividida por módulos de negocio. Cada módulo tendrá límites claros y no deberá acceder directamente a las tablas o repositorios internos de otro módulo.

### 2.2 Capas

1. **Domain**
   - Entidades y objetos de valor.
   - Reglas e invariantes del negocio.
   - Excepciones de dominio.
   - Interfaces de repositorios cuando pertenezcan al dominio.
   - No depende de FastAPI, SQLAlchemy, PostgreSQL, Redis ni librerías externas.

2. **Application**
   - Casos de uso / servicios de aplicación.
   - DTOs y contratos de entrada/salida.
   - Puertos para persistencia, reloj, notificaciones y proveedores externos.
   - Orquestación de operaciones y transacciones.
   - No contiene detalles HTTP ni consultas ORM.

3. **Infrastructure**
   - Implementaciones SQLAlchemy de repositorios.
   - Modelos ORM y mapeadores.
   - Configuración de PostgreSQL y Redis.
   - Adaptadores de proveedores externos.
   - Clientes HTTP, correo y tareas programadas.
   - Implementaciones técnicas de los puertos definidos por capas internas.

4. **Presentation**
   - Rutas y dependencias FastAPI.
   - Schemas HTTP de Pydantic.
   - Serialización y códigos HTTP.
   - Autenticación/autorización en el borde de la aplicación.
   - No debe contener reglas de negocio ni cálculos financieros.

### 2.3 Regla de dependencias

Las dependencias apuntan hacia el dominio:

`Presentation -> Application -> Domain`

`Infrastructure -> Application/Domain`

El dominio no importa nada de infraestructura o presentación. Los casos de uso dependen de abstracciones; la infraestructura las implementa. Evitar imports circulares y evitar que un módulo consulte directamente el repositorio privado de otro.

### 2.4 Modularidad

Cada módulo debe ser dueño de sus entidades, casos de uso, contratos y persistencia. La comunicación entre módulos se realizará mediante interfaces públicas, casos de uso expuestos o eventos internos explícitos, no mediante acceso directo a tablas ajenas.

---

## 3. Stack tecnológico requerido

| Área | Tecnología / decisión |
|---|---|
| Lenguaje | Python 3.12 o versión estable compatible validada al iniciar |
| API | FastAPI |
| Servidor ASGI | Uvicorn |
| Validación y configuración | Pydantic v2 y pydantic-settings |
| ORM | SQLAlchemy 2.x, estilo typed/declarative |
| Base de datos | PostgreSQL |
| Migraciones | Alembic |
| Caché y coordinación | Redis, opcional en MVP |
| Autenticación | JWT de corta duración y refresh token rotatorio |
| Hash de contraseña | Argon2id mediante librería mantenida |
| Cliente HTTP | httpx |
| Testing | pytest, pytest-asyncio cuando aplique, httpx TestClient/ASGI transport |
| Calidad | Ruff (lint/format), mypy o pyright, pre-commit |
| Contenedores | Docker y Docker Compose |
| Documentación API | OpenAPI generado por FastAPI |
| Logs | logging estructurado, sin datos financieros sensibles |
| CI | GitHub Actions o plataforma equivalente |

### 3.1 Decisiones técnicas

- Usar SQLAlchemy 2.x con `Mapped`, `mapped_column`, `select()` y sesiones explícitas.
- Elegir una estrategia de persistencia consistente: síncrona o asíncrona. Para el MVP se recomienda SQLAlchemy síncrono con FastAPI y endpoints `def`, o async de extremo a extremo si el equipo domina ese modelo. No mezclar sesiones síncronas y asíncronas arbitrariamente.
- PostgreSQL será la fuente de verdad. Redis nunca será el almacenamiento primario de saldos, deudas o movimientos.
- Usar `Decimal` para cantidades monetarias y tasas; nunca `float`.
- Usar `NUMERIC/DECIMAL` en PostgreSQL para dinero y porcentajes.
- Guardar timestamps en UTC; conservar zona horaria del usuario para calendarios y vencimientos.
- Usar UUID como identificador público de entidades.
- No exponer modelos SQLAlchemy directamente en respuestas HTTP.
- Mantener dependencias y versiones fijadas y actualizarlas mediante proceso controlado.

---

## 4. Estructura de proyecto propuesta

```text
finance_manager/
├── app/
│   ├── main.py
│   ├── bootstrap.py
│   ├── core/
│   │   ├── config.py
│   │   ├── logging.py
│   │   ├── security.py
│   │   ├── exceptions.py
│   │   ├── pagination.py
│   │   └── database/
│   │       ├── base.py
│   │       ├── session.py
│   │       └── unit_of_work.py
│   ├── modules/
│   │   ├── identity/
│   │   │   ├── domain/
│   │   │   ├── application/
│   │   │   ├── infrastructure/
│   │   │   └── presentation/
│   │   ├── financial_institutions/
│   │   │   ├── domain/
│   │   │   ├── application/
│   │   │   ├── infrastructure/
│   │   │   └── presentation/
│   │   ├── financial_products/
│   │   │   ├── domain/
│   │   │   ├── application/
│   │   │   ├── infrastructure/
│   │   │   └── presentation/
│   │   ├── accounts/
│   │   ├── credit_cards/
│   │   ├── liabilities/
│   │   ├── transactions/
│   │   ├── yields/
│   │   ├── budgets/
│   │   ├── goals/
│   │   ├── reminders/
│   │   ├── analytics/
│   │   └── integrations/
│   └── shared/
│       ├── domain/
│       ├── application/
│       └── infrastructure/
├── alembic/
│   ├── versions/
│   └── env.py
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contract/
│   └── e2e/
├── scripts/
├── docs/
├── .env.example
├── .dockerignore
├── .gitignore
├── alembic.ini
├── Dockerfile
├── compose.yaml
├── pyproject.toml
├── README.md
└── Makefile
```

La estructura interna de cada módulo debe seguir el mismo patrón, por ejemplo:

```text
credit_cards/
├── domain/
│   ├── entities/
│   ├── value_objects/
│   ├── repositories/
│   ├── services/
│   └── exceptions.py
├── application/
│   ├── dto/
│   ├── use_cases/
│   └── ports/
├── infrastructure/
│   ├── persistence/
│   │   ├── models.py
│   │   ├── repositories.py
│   │   └── mappers.py
│   └── adapters/
└── presentation/
    ├── router.py
    ├── schemas.py
    └── dependencies.py
```

No es obligatorio crear carpetas vacías o abstraer cada función. La estructura debe crecer conforme aparezcan responsabilidades reales.

---

## 5. Módulos de negocio y requerimientos funcionales

### 5.1 Identity & Access

- **FR-ID-001:** Registrar usuario con correo y contraseña.
- **FR-ID-002:** Verificar correo antes de habilitar operaciones sensibles.
- **FR-ID-003:** Iniciar y cerrar sesión.
- **FR-ID-004:** Emitir access token de vida corta.
- **FR-ID-005:** Emitir refresh token rotatorio; invalidar el anterior al renovar.
- **FR-ID-006:** Permitir revocar sesiones y cerrar todas las sesiones.
- **FR-ID-007:** Recuperar contraseña mediante token de un solo uso y expiración.
- **FR-ID-008:** Aislar todos los datos por `user_id`; ningún usuario puede leer o modificar recursos ajenos.
- **FR-ID-009:** Registrar fecha de creación, actualización y estado de cuenta.

### 5.2 Instituciones financieras y catálogos

- **FR-FI-001:** Permitir registrar instituciones financieras y emisores.
- **FR-FI-002:** Soportar catálogos editables de bancos, emisores, marcas y tipos de producto.
- **FR-FI-003:** Permitir productos personalizados cuando una institución o producto no exista en el catálogo.
- **FR-FI-004:** No codificar bancos o tarjetas específicos en enums rígidos.
- **FR-FI-005:** Permitir activar/desactivar productos sin borrar el historial.

### 5.3 Productos financieros dinámicos

El producto financiero debe ser extensible mediante tipo, institución, moneda, atributos y reglas configurables.

- **FR-PF-001:** Crear, consultar, actualizar, archivar y listar productos financieros del usuario.
- **FR-PF-002:** Registrar alias, institución, tipo, moneda, fecha de apertura y estado.
- **FR-PF-003:** Permitir metadatos adicionales validados por tipo de producto.
- **FR-PF-004:** Guardar únicamente identificadores seguros, alias y últimos cuatro dígitos de tarjetas cuando sean necesarios.
- **FR-PF-005:** Mantener historial de cambios relevantes, como tasas, límites y condiciones.

Tipos iniciales:
- Cuenta de débito.
- Cuenta de ahorro.
- Cuenta de inversión.
- Tarjeta de crédito.
- Préstamo personal.
- Crédito automotriz/hipotecario.
- Efectivo.
- Otros activos y pasivos configurables.

### 5.4 Cuentas de ahorro e inversión

- **FR-ACC-001:** Registrar saldo inicial, saldo actual conocido, moneda (MXN en el MVP) y fecha de actualización.
- **FR-ACC-001A:** Permitir que el usuario actualice manualmente el saldo de la cuenta sin requerir conexión bancaria.
- **FR-ACC-001B:** Diferenciar saldo capturado manualmente, saldo calculado por movimientos y saldo conciliado; mostrar cuál se utiliza para cada cálculo.
- **FR-ACC-002:** Configurar tasa de rendimiento anual, nominal o efectiva, según corresponda.
- **FR-ACC-003:** Configurar periodicidad de capitalización y periodicidad de abono.
- **FR-ACC-004:** Registrar límites de saldo, topes promocionales, tasas escalonadas y fechas de vigencia.
- **FR-ACC-005:** Registrar depósitos, retiros, intereses, comisiones y ajustes.
- **FR-ACC-006:** Calcular automáticamente rendimiento estimado diario, por periodo mensual y anual cada vez que cambie el saldo, la tasa o la regla aplicable.
- **FR-ACC-006A:** Permitir recalcular bajo demanda y consultar el cálculo vigente sin que el usuario tenga que introducir manualmente el rendimiento generado.
- **FR-ACC-007:** Mostrar por separado rendimiento estimado y rendimiento realmente abonado.
- **FR-ACC-008:** Permitir modificar las tasas conservando el historial y su vigencia.
- **FR-ACC-009:** Soportar cuentas con tasa variable y tasa fija.
- **FR-ACC-010:** Soportar retenciones/impuestos como datos configurables; no asumir una tasa fiscal universal.

### 5.5 Tarjetas de crédito

- **FR-CC-001:** Registrar emisor, alias, últimos cuatro dígitos, límite de crédito y moneda.
- **FR-CC-002:** Registrar fecha de corte y fecha límite de pago.
- **FR-CC-003:** Registrar saldo utilizado, saldo disponible y saldo al último corte.
- **FR-CC-004:** Registrar tasa ordinaria, tasa moratoria, CAT informativo y comisiones cuando el usuario disponga de ellos.
- **FR-CC-005:** Registrar pago mínimo, pago para no generar intereses y pago realizado.
- **FR-CC-006:** Calcular utilización de crédito.
- **FR-CC-007:** Generar calendario de próximos cortes y pagos.
- **FR-CC-008:** Permitir registrar pagos parciales y pagos totales.
- **FR-CC-009:** Diferenciar compras normales, meses sin intereses, promociones y disposiciones de efectivo.
- **FR-CC-010:** Registrar compras a meses sin intereses con monto original, mensualidad, plazo, mensualidades pagadas y saldo pendiente.
- **FR-CC-011:** No inferir el pago para no generar intereses únicamente a partir del saldo actual: debe capturarse desde el estado de cuenta o importarse de una fuente confiable.

### 5.6 Deudas y préstamos

- **FR-DEBT-001:** Registrar acreedor, tipo de deuda, saldo pendiente, moneda y fecha de contratación.
- **FR-DEBT-002:** Registrar tasa, tipo de tasa, método de cálculo, periodicidad y plazo.
- **FR-DEBT-003:** Registrar calendario de pagos, pago mínimo/cuota y vencimiento.
- **FR-DEBT-004:** Registrar abonos extraordinarios, comisiones, intereses y cargos.
- **FR-DEBT-005:** Calcular saldo estimado y tabla de amortización cuando se conozcan las condiciones necesarias.
- **FR-DEBT-006:** Mostrar costo estimado de intereses futuros bajo supuestos explícitos.
- **FR-DEBT-007:** Permitir cambiar condiciones conservando versiones históricas.
- **FR-DEBT-008:** Distinguir deuda revolvente de préstamo amortizable.

### 5.7 Movimientos y transacciones

- **FR-TX-001:** Registrar ingresos, gastos, transferencias, pagos, intereses, comisiones y ajustes.
- **FR-TX-002:** Asociar movimientos con una cuenta o producto financiero.
- **FR-TX-003:** Registrar fecha efectiva, fecha de captura, monto, moneda, descripción y categoría.
- **FR-TX-004:** Permitir categorías y subcategorías personalizadas.
- **FR-TX-005:** Permitir etiquetas, notas y adjuntos opcionales en una fase posterior.
- **FR-TX-006:** Evitar duplicados mediante claves externas/idempotencia en importaciones.
- **FR-TX-007:** Permitir conciliación entre saldo calculado y saldo reportado por el usuario.
- **FR-TX-008:** La captura manual será el flujo principal: el usuario registrará cada ingreso, gasto, compra, pago, transferencia o ajuste.
- **FR-TX-009:** Permitir editar o anular movimientos conservando auditoría y recalculando saldos derivados.
- **FR-TX-010:** Permitir importar CSV en una fase posterior con previsualización, validación y reporte de errores; no es requisito para el MVP.

### 5.8 Tasas y motor de rendimientos

- **FR-YIELD-001:** Representar cada tasa con valor, unidad, tipo, vigencia desde/hasta, fuente y fecha de captura.
- **FR-YIELD-002:** Diferenciar tasa nominal anual, tasa efectiva anual, tasa mensual y tasa diaria.
- **FR-YIELD-003:** Configurar frecuencia de capitalización: diaria, mensual, anual u otra soportada.
- **FR-YIELD-004:** Soportar tasas escalonadas por rango de saldo.
- **FR-YIELD-005:** Soportar topes de saldo que generan rendimiento.
- **FR-YIELD-006:** Calcular estimaciones con reglas explícitas y redondeo definido.
- **FR-YIELD-007:** Guardar snapshots de cálculo para explicar resultados históricos.
- **FR-YIELD-008:** Mostrar supuestos, periodo, saldo base, tasa aplicada, impuestos/retenciones considerados y fecha de cálculo.
- **FR-YIELD-009:** Recalcular automáticamente al cambiar saldo, tasa o condiciones, sin sobrescribir resultados históricos.
- **FR-YIELD-011:** Permitir actualización manual de saldo, tasa, topes y condiciones por parte del usuario.
- **FR-YIELD-012:** Generar una proyección diaria y acumulados por mes calendario; indicar que son estimaciones y no abonos confirmados.
- **FR-YIELD-013:** Registrar fecha y hora de la última actualización manual de cada dato de entrada.
- **FR-YIELD-010:** No afirmar que una estimación es un rendimiento garantizado.

### 5.9 Presupuestos y objetivos

- **FR-BUD-001:** Crear presupuestos mensuales por categoría.
- **FR-BUD-002:** Comparar gasto real contra presupuesto.
- **FR-BUD-003:** Crear objetivos de ahorro con monto objetivo y fecha meta.
- **FR-BUD-004:** Asociar aportaciones a objetivos.
- **FR-BUD-005:** Calcular avance y aportación periódica sugerida, identificándola como simulación.

### 5.10 Dashboard y analítica

- **FR-AN-001:** Consultar patrimonio neto: activos menos pasivos.
- **FR-AN-002:** Consultar total de deuda, saldos de ahorro e inversión.
- **FR-AN-003:** Consultar flujo de efectivo mensual.
- **FR-AN-004:** Consultar próximos pagos, cortes y vencimientos.
- **FR-AN-005:** Consultar distribución de gastos por categoría.
- **FR-AN-006:** Consultar intereses pagados y rendimientos recibidos.
- **FR-AN-007:** Comparar periodos.
- **FR-AN-008:** Permitir filtros por fecha, cuenta, institución, moneda y categoría.
- **FR-AN-009:** Mostrar la fecha de última actualización de cada dato y distinguir datos capturados manualmente de valores calculados.
- **FR-AN-010:** Mostrar rendimientos estimados del día y del mes, intereses efectivamente abonados, gastos del mes y pagos de deuda por separado.
- **FR-AN-011:** Mostrar una vista tipo hoja de cálculo con movimientos y totales agrupados por día, semana y mes.

### 5.11 Recordatorios

- **FR-REM-001:** Crear recordatorios de fechas de corte, pago, vencimientos y metas.
- **FR-REM-002:** Configurar anticipación y recurrencia.
- **FR-REM-003:** Registrar si el recordatorio fue enviado/atendido.
- **FR-REM-004:** Diseñar un puerto de notificaciones para agregar correo, push o mensajería sin acoplar el dominio al proveedor.

### 5.12 Integraciones externas (fuera del MVP)

- **FR-INT-001:** Definir una interfaz común `FinancialDataProvider` solo cuando se inicie la fase de integración.
- **FR-INT-002:** Implementar adaptadores independientes para cada agregador.
- **FR-INT-003:** Guardar consentimiento, proveedor, institución, alcance, fecha de autorización y expiración.
- **FR-INT-004:** Permitir desconectar/revocar una conexión y borrar tokens asociados.
- **FR-INT-005:** Sincronizar cuentas y movimientos de forma idempotente.
- **FR-INT-006:** Registrar estado, fecha de última sincronización, errores y reintentos.
- **FR-INT-007:** No almacenar credenciales bancarias del usuario.
- **FR-INT-008:** Permitir modo sandbox y datos simulados para desarrollo.
- **FR-INT-009:** Mantener captura manual como alternativa si un banco o proveedor no está disponible.

---

## 6. Modelo de dominio inicial

Entidades sugeridas:

- `User`
- `Session` / `RefreshToken`
- `FinancialInstitution`
- `FinancialProductType`
- `FinancialProduct`
- `Account`
- `CreditCard`
- `Debt`
- `Transaction`
- `TransactionCategory`
- `InterestRate`
- `YieldRule`
- `YieldCalculation`
- `Statement`
- `InstallmentPlan`
- `PaymentSchedule`
- `Budget`
- `SavingsGoal`
- `Reminder`
- `ExternalConnection`
- `ExternalAccountMapping`
- `SyncRun`
- `AuditLog`

### 6.1 Reglas del modelo

- Toda entidad perteneciente a un usuario debe incluir `user_id` o estar relacionada inequívocamente con una entidad que lo tenga.
- Las consultas deben aplicar aislamiento por usuario desde repositorios/casos de uso; nunca confiar en un `user_id` enviado libremente por el cliente.
- Usar claves foráneas, índices y restricciones únicas donde correspondan.
- Usar borrado lógico para catálogos/historial cuando sea necesario preservar trazabilidad.
- Guardar montos con precisión decimal y moneda explícita. En el MVP, todos los movimientos y productos del usuario se expresarán en MXN; conservar el campo `currency` para expansión futura.
- Las tasas deben incluir unidad y periodo; `5` sin especificar si significa 5% anual o mensual es un dato inválido.
- Separar saldo reportado por la institución, saldo calculado a partir de movimientos y saldo manual.
- No modelar todos los productos financieros con una tabla genérica de columnas arbitrarias. Usar un núcleo común `FinancialProduct` y extensiones tipadas para tarjetas, cuentas y préstamos.

---

## 7. Reglas de cálculo financiero

El motor de cálculo debe ser una pieza de dominio independiente de FastAPI y SQLAlchemy.

### 7.1 Rendimiento simple estimado

El usuario actualiza manualmente el saldo y la tasa; el sistema calcula automáticamente los importes estimados y los presenta como proyección. Como aproximación para una tasa nominal anual simple:

`rendimiento = saldo × tasa_anual × días / base_días`

La base de días debe ser configurable y explícita (por ejemplo, 365 o 360), según las condiciones del producto.

### 7.2 Tasa efectiva anual

Cuando la tasa sea efectiva anual y se requiera estimar crecimiento compuesto:

`saldo_futuro = saldo_inicial × (1 + tasa_EA)^(días / base_días)`

No aplicar esta fórmula si el producto usa otra convención contractual.

### 7.3 Tasas escalonadas y límites

- Calcular cada tramo por separado.
- Aplicar el tope únicamente al saldo elegible.
- Definir si el excedente no genera rendimiento o genera una tasa diferente.
- Conservar la regla vigente para cada fecha histórica.

### 7.4 Redondeo

- Mantener precisión interna suficiente.
- Redondear al presentar o registrar movimientos según la regla del producto.
- Definir explícitamente el modo de redondeo.
- Probar límites, valores negativos, cero, cambios de tasa y periodos parciales.

### 7.5 Tarjetas y deudas

No calcular intereses contractuales exactos sin conocer saldo promedio, fechas, tasa aplicable, periodo, pagos, comisiones, promociones y reglas del emisor. En ausencia de datos, mostrar una simulación con supuestos visibles.

---

## 8. API REST propuesta

Prefijo: `/api/v1`

La API debe priorizar operaciones manuales rápidas y endpoints de consulta para alimentar tablas tipo Excel y tarjetas de resumen. Los endpoints de sincronización bancaria e importación se consideran posteriores al MVP.

### Identity
- `POST /auth/register`
- `POST /auth/login`
- `POST /auth/refresh`
- `POST /auth/logout`
- `POST /auth/logout-all`
- `POST /auth/password/forgot`
- `POST /auth/password/reset`
- `GET /users/me`
- `PATCH /users/me`

### Catálogos
- `GET /institutions`
- `POST /institutions` (administrativo o catálogo personal según permisos)
- `GET /financial-product-types`

### Productos y cuentas
- `GET /financial-products`
- `POST /financial-products`
- `GET /financial-products/{product_id}`
- `PATCH /financial-products/{product_id}`
- `DELETE /financial-products/{product_id}`
- `GET /accounts`
- `POST /accounts`
- `GET /accounts/{account_id}`
- `PATCH /accounts/{account_id}`
- `POST /accounts/{account_id}/balance-adjustments` — captura manual de saldo conocido.

### Tarjetas
- `GET /credit-cards`
- `POST /credit-cards`
- `GET /credit-cards/{card_id}`
- `PATCH /credit-cards/{card_id}`
- `GET /credit-cards/{card_id}/payment-calendar`
- `POST /credit-cards/{card_id}/payments`

### Deudas
- `GET /debts`
- `POST /debts`
- `GET /debts/{debt_id}`
- `PATCH /debts/{debt_id}`
- `GET /debts/{debt_id}/amortization`
- `POST /debts/{debt_id}/payments`

### Movimientos — captura manual
- `GET /transactions`
- `POST /transactions`
- `GET /transactions/{transaction_id}`
- `PATCH /transactions/{transaction_id}`
- `DELETE /transactions/{transaction_id}` (anulación lógica/auditada)
- `GET /ledger` — libro cronológico tipo Excel con filtros y totales.
- `POST /transactions/import/preview` (fase posterior)
- `POST /transactions/import/confirm` (fase posterior)

### Rendimientos
- `GET /yield-rules`
- `POST /yield-rules`
- `PATCH /yield-rules/{rule_id}`
- `POST /yield-calculations/preview`
- `GET /accounts/{account_id}/yield-history`

### Presupuestos y metas
- `GET /budgets`
- `POST /budgets`
- `GET /goals`
- `POST /goals`
- `PATCH /goals/{goal_id}`

### Dashboard y recordatorios
- `GET /dashboard/summary`
- `GET /analytics/cash-flow`
- `GET /analytics/net-worth`
- `GET /reminders`
- `POST /reminders`

### Integraciones (fuera del MVP)
- `GET /integrations/providers`
- `POST /integrations/{provider}/connect`
- `GET /integrations/connections`
- `POST /integrations/connections/{connection_id}/sync`
- `DELETE /integrations/connections/{connection_id}`

Todas las rutas deben tener validación, autorización, respuestas de error consistentes, paginación para colecciones y documentación OpenAPI.

---

## 9. Docker y entorno local

### 9.1 Servicios

`compose.yaml` debe levantar:

1. `api`: backend FastAPI.
2. `db`: PostgreSQL con volumen persistente y healthcheck.
3. `redis`: opcional; puede incluirse en el entorno, pero no debe ser requisito para registrar movimientos ni calcular rendimientos en el MVP.
4. Opcional en desarrollo: servicio separado para ejecutar migraciones o worker de tareas.

Para el MVP, PostgreSQL es suficiente para persistencia y cálculos bajo demanda. No introducir una cola de tareas ni caché distribuida hasta que exista una necesidad medida.

### 9.2 Requerimientos Docker

- Dockerfile multi-stage o de producción con usuario no-root.
- Imagen base oficial y versión fijada.
- Instalar dependencias desde lockfile.
- No copiar `.env` ni secretos dentro de la imagen.
- `.dockerignore` para excluir `.git`, `.venv`, cachés, pruebas locales innecesarias y secretos.
- Healthcheck para API y PostgreSQL.
- Volumen nombrado para persistencia de PostgreSQL.
- Variables de entorno para conexión, secretos y configuración.
- `depends_on` con `service_healthy` donde aplique.
- Reinicio controlado de servicios.
- No publicar PostgreSQL/Redis a internet en producción.
- En desarrollo, exponer puertos locales documentados.
- Ejecutar migraciones como paso explícito de despliegue; evitar que múltiples réplicas ejecuten Alembic simultáneamente al arrancar.

### 9.3 Variables de entorno esperadas

- `APP_ENV`
- `APP_NAME`
- `APP_DEBUG`
- `API_V1_PREFIX`
- `DATABASE_URL`
- `REDIS_URL`
- `JWT_SECRET_KEY`
- `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`
- `JWT_REFRESH_TOKEN_EXPIRE_DAYS`
- `CORS_ORIGINS`
- `LOG_LEVEL`

El `.env.example` contendrá valores de ejemplo no secretos. Los secretos reales deben generarse fuera del repositorio.

### 9.4 Comandos esperados

- `docker compose up --build -d`
- `docker compose logs -f api`
- `docker compose exec api alembic upgrade head`
- `docker compose exec api pytest`
- `docker compose down`
- `docker compose down -v` (solo para eliminar deliberadamente los datos locales persistidos)

---

## 10. Seguridad y privacidad

- Hash de contraseñas con Argon2id.
- Access tokens cortos y refresh tokens rotatorios, almacenando hashes de refresh tokens cuando corresponda.
- Cookies `HttpOnly`, `Secure` y `SameSite` si se usa autenticación basada en cookies desde navegador; definir protección CSRF según el flujo.
- TLS obligatorio en despliegues públicos.
- CORS con allowlist, nunca comodín con credenciales.
- Rate limiting en login, recuperación de contraseña y endpoints sensibles.
- Validación de autorización por recurso y usuario.
- No registrar tokens, contraseñas, números completos de cuenta/tarjeta ni descripciones financieras sensibles.
- Cifrar secretos de integraciones en reposo con gestión de claves separada.
- Rotación y revocación de credenciales.
- Auditoría para cambios de tasas, saldos, pagos y conexiones.
- Política de retención, exportación y eliminación de datos.
- Backups cifrados y pruebas periódicas de restauración.
- Dependencias escaneadas y actualizadas.
- No incluir datos financieros reales en fixtures, logs ni ambientes de prueba.

**Nota:** antes de ofrecer el producto a terceros, revisar obligaciones aplicables de privacidad, protección de datos personales, contratos de agregación, consentimiento y regulación financiera en México con asesoría especializada.

---

## 11. Requerimientos no funcionales

- **NFR-001 Mantenibilidad:** módulos pequeños, responsabilidades explícitas y bajo acoplamiento.
- **NFR-002 Testabilidad:** reglas de dominio testeables sin levantar PostgreSQL ni FastAPI.
- **NFR-003 Rendimiento:** paginación e índices para consultas frecuentes; medir antes de optimizar.
- **NFR-004 Consistencia:** operaciones financieras críticas dentro de transacciones de base de datos.
- **NFR-005 Precisión:** aritmética decimal para dinero y tasas.
- **NFR-006 Observabilidad:** logs estructurados, request ID y métricas básicas.
- **NFR-007 Disponibilidad:** health/readiness endpoints y manejo de fallos de dependencias.
- **NFR-008 Portabilidad:** desarrollo y despliegue reproducibles mediante Docker.
- **NFR-009 Seguridad:** aislamiento multiusuario, secretos fuera del repositorio y mínimo privilegio.
- **NFR-010 Documentación:** README, decisiones arquitectónicas (ADR), OpenAPI y comentarios útiles.
- **NFR-011 Compatibilidad:** migraciones hacia adelante y política explícita de cambios de API.
- **NFR-012 Accesibilidad de datos:** exportación de datos del usuario en formato interoperable en una fase posterior.

---

## 12. Calidad de código y estándares Senior

- Type hints en todo el código de aplicación.
- Funciones y clases con una sola responsabilidad clara.
- Nombres expresivos; evitar abreviaturas ambiguas.
- No usar `Any` salvo justificación documentada.
- No esconder errores con `except Exception: pass`.
- Excepciones de dominio y de aplicación específicas.
- No incluir lógica de negocio en routers, schemas o modelos ORM.
- No crear una abstracción/interface por cada función sin necesidad real.
- No usar repositorios genéricos que oculten operaciones de negocio importantes.
- Mantener consultas SQLAlchemy dentro de infraestructura.
- Casos de uso explícitos: `CreateCreditCard`, `RegisterPayment`, `CalculateAccountYield`.
- Comentarios para explicar el porqué, reglas financieras, decisiones no obvias y restricciones; no comentar línea por línea lo que el código ya expresa.
- Docstrings en módulos, clases y funciones públicas con propósito, parámetros, retorno, errores y supuestos cuando agreguen claridad.
- Usar linters, formatter, type checker y tests en CI.
- Cada decisión arquitectónica relevante debe documentarse en un ADR breve.

---

## 13. Estrategia de pruebas

1. **Unitarias:** entidades, value objects, cálculos de tasas, amortización, calendario y reglas de negocio.
2. **Integración:** repositorios SQLAlchemy, constraints, transacciones y migraciones contra PostgreSQL real de test.
3. **API:** autenticación, permisos, validación, paginación y códigos HTTP.
4. **Contrato:** adaptadores de proveedores externos con fixtures/sandbox.
5. **E2E:** registrar usuario, crear cuenta, registrar movimientos y consultar dashboard.
6. **Seguridad:** aislamiento entre usuarios, expiración/revocación de tokens, rate limiting y acceso a recursos ajenos.
7. **Regresión financiera:** casos de redondeo, años bisiestos, periodos parciales, cambios de tasa, topes y saldo cero.

No depender exclusivamente de SQLite para probar persistencia: las pruebas de integración deben ejecutarse contra PostgreSQL para detectar diferencias reales de tipos, constraints y transacciones.

---

## 14. Fases de implementación

### Fase 0 — Fundaciones
- Repositorio, configuración, Docker Compose, PostgreSQL, SQLAlchemy y Alembic.
- FastAPI con health check y OpenAPI.
- Estructura modular y reglas de dependencias.
- Ruff, type checking, pytest y CI inicial.

### Fase 1 — Usuarios y seguridad
- Registro, login, refresh, logout y perfil.
- Aislamiento multiusuario.
- Auditoría mínima.

### Fase 2 — Libro financiero y cuentas
- Productos y cuentas dinámicas.
- Captura manual de saldos.
- Registro manual de ingresos, gastos, compras y transferencias.
- Vista tipo Excel con filtros y totales.
- Cuentas de ahorro e inversión.

### Fase 3 — Crédito y deudas
- Tarjetas, cortes y pagos.
- Deudas y préstamos.
- Calendarios y amortización.

### Fase 4 — Motor financiero
- Tasas históricas.
- Rendimientos estimados y reales.
- Reglas escalonadas, topes y snapshots.
- Pruebas de precisión y explicación de cálculos.

### Fase 5 — Dashboard
- Patrimonio neto, flujo de efectivo, presupuestos, objetivos y recordatorios.

### Fase 6 — Importación
- CSV, previsualización, mapeo de columnas, deduplicación y conciliación.

### Fase 7 — Importación e integraciones opcionales
- Evaluar primero si la captura manual cubre las necesidades reales.
- Agregar importación CSV si reduce trabajo repetitivo.
- Evaluar proveedores, cobertura, contrato, costos y consentimiento.
- Implementar sandbox y, solo si aporta valor, integrar un proveedor mediante adaptador.
- Sincronización, revocación y observabilidad.

---

## 15. Criterios de aceptación del MVP

El MVP se considera funcional cuando:

- Se puede levantar API, PostgreSQL y Redis mediante Docker Compose.
- Alembic crea y actualiza el esquema de base de datos.
- Un usuario puede registrarse e iniciar sesión de forma segura.
- Un usuario puede crear y administrar cuentas, tarjetas y deudas personalizadas.
- Puede registrar manualmente ingresos, gastos, compras, pagos y transferencias.
- Puede consultar un libro de movimientos tipo Excel con filtros y totales.
- Puede actualizar manualmente saldos y tasas.
- El sistema calcula automáticamente rendimientos diarios y mensuales estimados.
- Puede configurar tasas y vigencias sin cambiar código.
- El sistema calcula rendimientos estimados con supuestos visibles.
- Puede consultar patrimonio neto, deuda total y próximos pagos.
- Un usuario no puede acceder a datos de otro usuario.
- Existen pruebas unitarias e integración para las reglas financieras críticas.
- README explica instalación, configuración, migraciones, pruebas y decisiones de arquitectura.

---

## 16. Decisiones que deben confirmarse antes de implementar

1. **Uso:** diseñar con aislamiento por usuario, aunque la primera instalación sea personal.
2. **Moneda:** MXN como moneda principal y única del MVP; permitir expansión posterior.
3. **Movimientos:** captura manual como flujo central; importación CSV e integración bancaria quedan fuera del MVP.
4. **Rendimientos:** actualización manual de saldos y tasas, con cálculos automáticos diarios y mensuales estimados.
5. **Persistencia:** SQLAlchemy síncrono recomendado para mantener simple el primer desarrollo, salvo que exista un motivo concreto para async.
6. **Redis:** opcional y no requerido para las operaciones financieras principales.

---

## 17. Investigación preliminar de integraciones bancarias en México

La integración bancaria es viable técnicamente mediante proveedores de Open Finance/agregación, pero no debe asumirse que existe una API pública, gratuita y uniforme para todos los bancos.

### Proveedores para evaluar

**Belvo**
- Documentación para desarrolladores: https://developers.belvo.com/
- Plataforma de Open Finance para Latinoamérica.
- La cobertura y los productos disponibles dependen del país, institución y contrato.
- Evaluar sandbox, acceso a cuentas, movimientos, saldos, pagos, costos y requisitos de producción.

**Finerio Connect**
- Sitio: https://www.finerioconnect.com/
- Agregación bancaria, categorización e información financiera.
- Publica cobertura de instituciones mexicanas, incluyendo BBVA, Citibanamex, Santander, American Express, Invex, Scotiabank, Banorte, Inbursa, Banco Azteca, BanCoppel, Banregio y Hey Banco, entre otras.
- La cobertura comercial publicada debe confirmarse con el proveedor para el caso de uso, tipo de cuenta y disponibilidad técnica exacta.

### Contexto regulatorio

La Ley para Regular las Instituciones de Tecnología Financiera contempla el intercambio de datos financieros mediante APIs. Sin embargo, la implementación de reglas para datos transaccionales de clientes en México ha sido parcial y debe verificarse con fuentes regulatorias y asesoría legal antes de una integración productiva. Algunos proveedores operan mediante conexiones propias, que no equivalen necesariamente a una API bancaria estandarizada.

Fuentes de consulta:
- Ley Fintech, DOF: https://sidof.segob.gob.mx/notas/docFuente/5515623
- Belvo Developers: https://developers.belvo.com/
- Finerio Connect: https://www.finerioconnect.com/
- Finerio Connect — agregación: https://www.finerioconnect.com/products/bank-aggregation
- Panorama de Open Finance en México: https://openfinance.institute/regulacion/mexico

### Recomendación de arquitectura

Crear un módulo `integrations` con puertos y adaptadores:

```text
integrations/
├── domain/
│   ├── entities/
│   └── ports/
├── application/
│   └── use_cases/
├── infrastructure/
│   └── providers/
│       ├── belvo/
│       ├── finerio/
│       └── sandbox/
└── presentation/
    └── router.py
```

El resto del sistema no debe conocer los detalles de Belvo o Finerio. Cada adaptador transforma la respuesta externa a contratos internos normalizados. Así se puede cambiar de proveedor sin reescribir cuentas, transacciones o dashboard.

---

## 18. Decisiones confirmadas para el MVP

Estas decisiones sustituyen cualquier alternativa anterior que contradiga esta sección:

- **Modelo de uso:** libro de finanzas personales, similar a un Excel dinámico, enfocado en que el usuario entienda y administre sus propios movimientos.
- **Registro de movimientos:** manual. El usuario captura cada compra, gasto, ingreso, pago, transferencia y ajuste. No se requiere conexión bancaria para operar.
- **Rendimientos:** modalidad mixta. El usuario actualiza manualmente saldos, tasas y condiciones; la aplicación calcula automáticamente rendimientos diarios, mensuales y anuales estimados.
- **Moneda:** MXN como moneda principal y única del MVP.
- **Datos de rendimiento:** separar estimaciones calculadas de intereses realmente abonados. Nunca presentar una proyección como dinero recibido.
- **Prioridad funcional:** libro de movimientos, tarjetas y deudas, cuentas con rendimientos, calendario de pagos y resumen de ingresos/gastos.
- **Integraciones bancarias:** no forman parte del MVP. Mantener una frontera arquitectónica para agregarlas después sin hacer que el sistema dependa de ellas.

### 18.1 Recomendación de experiencia de usuario

El backend debe facilitar estas vistas principales:

1. **Resumen:** dinero en cuentas, deuda total, gasto del mes, rendimiento estimado del día y del mes.
2. **Libro:** tabla cronológica con fecha, concepto, categoría, cuenta/tarjeta, tipo y monto.
3. **Cuentas:** saldo, tasa, rendimiento diario y acumulado mensual.
4. **Tarjetas:** límite, saldo utilizado, disponible, fecha de corte y fecha de pago.
5. **Deudas:** saldo pendiente, tasa, pago requerido y calendario.
6. **Reportes:** ingresos contra gastos, evolución de saldos, intereses generados contra intereses pagados.

### 18.2 Reglas contables de aplicación para evitar duplicar gastos

- Una compra con tarjeta se registra como gasto y aumenta la deuda de la tarjeta.
- El pago de esa tarjeta reduce la deuda y el saldo de la cuenta bancaria utilizada; no vuelve a contarse como gasto de consumo.
- Una transferencia entre cuentas propias no es ingreso ni gasto consolidado.
- Un interés abonado en una cuenta se registra como ingreso financiero real cuando se confirma; la proyección diaria permanece como dato calculado.
- Un ajuste manual de saldo debe quedar identificado como ajuste/conciliación y no inventar un ingreso o gasto.
- Si se edita o anula un movimiento, recalcular las vistas derivadas y conservar trazabilidad.

---

## 19. Instrucción general para el equipo de desarrollo

Implementar el proyecto por fases y entregar código ejecutable, no solamente esqueletos o pseudocódigo. Cada módulo debe incluir sus casos de uso, validaciones, persistencia, rutas, pruebas y documentación necesarias para la funcionalidad que realmente implemente.

Priorizar claridad, seguridad, precisión financiera y mantenibilidad sobre abstracciones prematuras. Toda regla financiera debe tener una definición explícita, ejemplos y pruebas automatizadas. No asumir datos, tasas, comisiones ni condiciones contractuales que el usuario no haya proporcionado.

**Resultado esperado:** una API financiera personal modular, segura, extensible y fácil de mantener, con una base sólida para incorporar una interfaz web/móvil e integraciones bancarias en etapas posteriores.
