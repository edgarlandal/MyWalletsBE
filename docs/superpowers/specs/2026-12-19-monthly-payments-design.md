# Diseño — Módulo de Pagos Mensuales (`monthly_payments`)

Fecha: 2026-12-19 · Estado: aprobado por el usuario (2026-12-19), incluidas las calls de §10

## 1. Intención

Hoy una deuda es un solo número (deuda total + pago mensual). El usuario quiere ver
**cuánto paga cada mes, por tarjeta/deuda** (diciembre $X, enero $Y…), y que la deuda
total se mantenga sola: al marcar un mes como pagado baja; al registrar una compra a
meses sube. Para qué: saber cuánto dinero necesita cada mes sin cuadrar a mano.

## 2. Objetivos, no-objetivos, anti-objetivos

**Objetivos**
- Tres formas de crear un plan sobre una deuda existente:
  1. **Manual**: uno o varios renglones (mes, monto) escritos a mano.
  2. **Compra a meses**: total, descripción, fecha de compra, plazo; con o sin intereses.
  3. **Diferido**: "este mes difiero $X de mi deuda a N meses" con un cargo en monto fijo o %.
- Vista por meses: total por mes, desglosado por deuda y por renglón.
- Marcar renglón pagado / desmarcar, con check opcional "pagar desde una cuenta".
- Ajuste automático de la deuda total y del pago mensual en Deudas.

**No-objetivos (V1)**: notificaciones de estos renglones, frontend, liquidar un plan
completo de un golpe (se paga renglón por renglón), monedas distintas de MXN, IVA.

**Anti-objetivos (sería un fracaso aunque "funcione")**
- Que la deuda total quede inflada (p. ej. sumar dos veces lo diferido).
- Que el saldo de una cuenta cambie sin que el usuario marcara "pagar desde una cuenta".
- Que un pago deje la deuda y la cuenta descuadradas (todo o nada, una transacción).

## 3. Restricciones

- `AGENTS.md`: 4 capas + `public_api.py`; solo interfaces públicas entre módulos.
- Persistencia **síncrona** (`Session`, `get_db`), como el resto del proyecto (desviación ya
  documentada en `docs/ARQUITECTURA.md`).
- Deudas solo vía `liabilities/public_api.py` (`get_for_update`, `set_total_debt`,
  `set_monthly_payment`); Mi dinero solo vía `finance/public_api.py`
  (`record_liability_payment`, `reverse_liability_payment`). Ninguna hace commit: el Unit of
  Work de este módulo decide.
- Decisiones confirmadas el 2026-12-14 (ver §6).

## 4. Enfoques considerados

1. **Módulo nuevo `monthly_payments`** — tablas propias, habla con Deudas y Mi dinero por
   sus `public_api`. Cumple `AGENTS.md`, no engorda Deudas. Más archivos de arranque.
   **Elegido por el usuario.**
2. Extender `liabilities` reutilizando `installment_plans`. Menos código, pero mezcla
   calendario con ciclos de facturación y agranda un módulo ya grande.
3. Cálculo al vuelo sin guardar renglones. Descartado: no permite marcar pagado ni capturar
   montos a mano.

## 5. Modelo

### Plan (`monthly_payment_plans`)
| campo | notas |
|---|---|
| id, user_id, debt_id | debt_id: FK de BD a `debts.id` (documentada), sin `relationship()` |
| kind | `manual` \| `purchase` \| `deferral` |
| description | obligatoria, ≤120 |
| principal | manual: suma de renglones; compra: total de la compra; diferido: monto diferido |
| charge | intereses (compra) o cargo (diferido); 0 en manual / MSI |
| total_to_pay | principal + charge = suma de renglones |
| term_months | 1–120 |
| purchase_date | solo compra; ≤ hoy |
| annual_rate, method | solo compra con intereses; rate ≤ 500 %; method `french`\|`flat` obligatorio si rate > 0 |
| charge_type, charge_value | solo diferido: `amount` \| `percent` |
| status | `active` \| `completed` \| `cancelled` |
| created_at, updated_at, version | |

### Renglón (`monthly_payment_installments`)
| campo | notas |
|---|---|
| id, plan_id, user_id | |
| number | 1..N |
| month | `date` siempre día 1 del mes |
| amount | monto programado |
| paid_amount | 0 si pendiente |
| overpaid_amount | excedente de paid_amount sobre amount |
| status | `pending` \| `paid` |
| paid_on | fecha real de pago, ≤ hoy |
| source_account_id | null = "no pagado desde una cuenta" |

Unicidad `(plan_id, number)`. Dinero `Numeric(18,2)`, redondeo `ROUND_HALF_UP`; el
residuo de centavos va al **último** renglón para que la suma sea exacta.

## 6. Reglas de negocio

**Efecto en Deudas al crear**
| tipo | deuda total | pago mensual |
|---|---|---|
| manual | no cambia (ya está en la deuda) | no cambia |
| compra | `+ total_to_pay` (valida crédito disponible, V1) | `+` renglón del mes actual o el primero |
| diferido | `+ charge` solamente (lo diferido ya estaba en la deuda) | igual que compra |

- Diferido: `principal ≤ deuda total` actual. Cargo `percent` = principal × valor / 100.
- Compra sin intereses: renglón = total / N. Con intereses: `french` (cuota fija) o `flat`
  (interés simple sobre el total: total × tasa mensual × N, repartido en N).
- Primer mes: por defecto el **mes siguiente** a la fecha de compra / al mes actual en
  diferido; el usuario puede indicar otro `first_month` (no anterior al mes de compra).
- Préstamos (sin límite de crédito): V1 no aplica; sí V2 (pago mensual ≤ deuda total).

**Pagar un renglón** (`amount` por defecto = monto del renglón; `paid_on` ≤ hoy)
1. Bloquea la deuda (`get_for_update`).
2. Deuda total `− paid_amount` (mínimo 0; el excedente también baja la deuda y queda en
   `overpaid_amount`).
3. Si viene `source_account_id`: `record_liability_payment` (falla si saldo insuficiente o
   cuenta archivada → nada se guarda).
4. Si era el último pendiente: plan `completed` y su cuota sale del pago mensual.
5. Commit único. Idempotente con header `Idempotency-Key` (como en Deudas).

**Pagar un mes completo de una deuda** (decisión del usuario, 2026-12-19): marca todos
los renglones pendientes de esa deuda en ese mes, cada uno por su monto, en una sola
transacción. Si viene `source_account_id` sale **un solo** movimiento de la cuenta por la
suma. El check por renglón se conserva para casos sueltos.

**Pagos de mensualidades solo aquí** (decisión del usuario, 2026-12-19): este módulo es
donde se marcan las mensualidades. El "registrar pago" del ciclo de Deudas queda para
abonos sueltos; no se conectan. Usar ambos para la misma mensualidad descuenta dos veces
(documentarlo en la API).

**Desmarcar** (deshacer error): deuda `+ paid_amount`, si hubo cuenta
`reverse_liability_payment`, renglón vuelve a `pending`, plan a `active` si estaba
completado.

**Cancelar plan**: solo si **ningún** renglón está pagado; revierte exactamente lo que
sumó al crearlo (deuda y pago mensual). Para planes con pagos se desmarcan primero.

**Editar renglón**: solo en planes `manual` y renglones `pending` (monto y mes).

## 7. API (`/api/v1/monthly-payments`)

| método | ruta | qué hace |
|---|---|---|
| POST | `/plans/manual` | crea plan manual con lista de renglones |
| POST | `/plans/purchase` | compra a meses |
| POST | `/plans/deferral` | diferido |
| GET | `/plans?debt_id=&status=` | lista planes |
| GET | `/plans/{id}` | plan con renglones |
| DELETE | `/plans/{id}` | cancelar (204) |
| PATCH | `/installments/{id}` | editar renglón manual pendiente |
| POST | `/installments/{id}/payment` | marcar pagado `{amount?, paid_on, source_account_id?}` |
| DELETE | `/installments/{id}/payment` | desmarcar |
| POST | `/debts/{debt_id}/months/{YYYY-MM}/payment` | pagar el mes completo `{paid_on, source_account_id?}` |
| GET | `/calendar?from=YYYY-MM&to=YYYY-MM&debt_id=` | vista por meses: total, por deuda, renglones |

`/calendar` limita el rango a 24 meses. Errores con el formato uniforme de `core/exceptions.py`.

## 8. Cambios fuera del módulo

- `liabilities/public_api.py`: agregar `list_accounts(session, user_id)` (id, nombre) para
  mostrar nombres de deuda en el calendario sin leer tablas ajenas.
- Amortización francesa: hoy vive en `liabilities/domain/amortization.py`. Se mueve a
  `shared/domain/amortization.py` (lo usan 2 módulos) y Deudas la importa de ahí.
- El endpoint MSI de Deudas (`/cards/{id}/installment-plans`) se retira en la última entrega;
  la tabla `installment_plans` **se queda** porque `debt_payments.installment_plan_id` la
  referencia.
- Migración `0005_monthly_payments`; registro en `main.py`, `migrations/env.py`,
  contratos de import-linter, carpetas de tests.

## 9. Entregas (con visto bueno entre cada una)

1. Dominio: entidades, cálculo de renglones, reglas + tests unitarios.
2. Aplicación: casos de uso con fakes de los gateways + tests.
3. Infra + API: modelos, migración, repos, adaptadores de gateways, routers + e2e.
4. Retiro del endpoint MSI viejo y docs.

## 10. Calls del diseñador (corrígelas si no aplican)

- Primer mes por defecto = mes siguiente.
- Residuo de centavos al último renglón.
- Cancelar solo sin pagos; no hay "liquidar" en V1.
- El pago mensual de la deuda sube por la cuota del plan mientras está activo.
- Un pago desmarcado no borra historial de la cuenta: se registra el movimiento inverso.
