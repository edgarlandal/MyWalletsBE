# Pagos Mensuales Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Módulo `monthly_payments`: planes (manual, compra a meses, diferido) con renglones mes a mes por deuda, vista por meses y pago por renglón o por mes que ajusta la deuda total y, opcionalmente, descuenta de una cuenta.

**Architecture:** Módulo nuevo con 4 capas + `public_api.py`. La aplicación depende de dos puertos (`DebtGateway`, `AccountGateway`) cuyos adaptadores llaman a `liabilities/public_api.py` y `finance/public_api.py` dentro de la misma `Session`; el `SqlAlchemyUnitOfWork` del módulo hace el único commit.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2.0 **síncrono** (`Session`, `get_db`), Alembic, pytest (SQLite en memoria como el resto del repo).

**Spec:** `docs/superpowers/specs/2026-12-19-monthly-payments-design.md`

## Global Constraints

- Dinero `Decimal`, columnas `Numeric(18, 2)`, redondeo `ROUND_HALF_UP` a `0.01`; el residuo de centavos va al **último** renglón.
- Plazo 1–120 meses. Tasa anual en **porcentaje** (`36` = 36 %), 0–500. Método `french` | `flat`, obligatorio si tasa > 0.
- `purchase_date` ≤ hoy; `paid_on` ≤ hoy. "Hoy" = fecha en `America/Mexico_City`.
- Mes = `date` con día 1. En la API, `YYYY-MM`. El rango de `/calendar` es de 24 meses como máximo.
- Solo MXN. Sin `relationship()` hacia otros módulos; FK de BD a `debts.id` y `users.id` permitidas.
- Imports absolutos `app.`; `mypy --strict`, `ruff`, `lint-imports` y `pytest` en verde al cerrar cada tarea.
- Errores del módulo: `MonthlyPaymentNotFoundError(NotFoundError)` 404, `MonthlyPaymentConflictError(ConflictError)` 409, `MonthlyPaymentValidationError(ValidationError)` 422.
- Commits por ruta (`git commit -- <paths>`): el árbol tiene cambios ajenos sin commitear.
- **Desviación del spec:** en lugar del header `Idempotency-Key`, pagar un renglón ya pagado devuelve 409 y pagar un mes sin renglones pendientes también. Así un reintento nunca descuenta dos veces y no hace falta guardar llaves.

## Review Focus

1. **Centavos:** con $1,000 a 3 meses, los renglones son 333.33 / 333.33 / 333.34 y suman exacto. → Task 2
2. **Pago desde una cuenta sin saldo:** la deuda no cambia y no hay commit. → Task 4
3. **Diferir más que la deuda actual:** 422 y no se guarda nada. → Task 3
4. **Sobrepago:** pagar $600 un renglón de $500 baja la deuda $600 (mínimo 0) y guarda `overpaid_amount` = 100. → Task 4
5. **Renglón o plan de otro usuario:** 404, sin filtrar información. → Tasks 4 y 7

---

## Entrega 1 — Dominio

### Task 1: Mover amortización a `shared`

**Files:**
- Move: `src/app/modules/liabilities/domain/amortization.py` → `src/app/shared/domain/amortization.py` (`git mv`)
- Modify: `liabilities/application/dtos.py`, `liabilities/application/use_cases/get_amortization.py`, `tests/unit/modules/liabilities/test_amortization.py` (solo imports)

**Interfaces:**
- Produces: `app.shared.domain.amortization.calculate_amortization`, `monthly_rate`, `Installment`, `MONEY_QUANTUM`

- [ ] **Step 1:** `git mv` y actualiza los 3 imports a `app.shared.domain.amortization`.
- [ ] **Step 2:** `uv run pytest -q` → 160 passed; `uv run lint-imports` → contratos OK.
- [ ] **Step 3:** Commit `"shared: amortización compartida entre módulos"`.

### Task 2: Entidades, cálculo de renglones y reglas

**Files:**
- Create: `src/app/modules/monthly_payments/__init__.py`, `domain/__init__.py`, `domain/exceptions.py`, `domain/months.py`, `domain/schedule.py`, `domain/entities.py`, `domain/repositories.py`
- Test: `tests/unit/modules/monthly_payments/test_schedule.py`, `test_entities.py`

**Interfaces (Produces):**

```python
# domain/months.py
def month_start(day: date) -> date
def add_months(month: date, count: int) -> date            # month es día 1

# domain/schedule.py
class PlanKind(StrEnum): MANUAL="manual"; PURCHASE="purchase"; DEFERRAL="deferral"
class InterestMethod(StrEnum): FRENCH="french"; FLAT="flat"
class ChargeType(StrEnum): AMOUNT="amount"; PERCENT="percent"
MAX_TERM_MONTHS = 120; MAX_ANNUAL_RATE = Decimal("500")
def split_evenly(total: Decimal, term: int) -> list[Decimal]
def purchase_amounts(principal: Decimal, term: int, annual_rate: Decimal,
                     method: InterestMethod | None) -> list[Decimal]
def deferral_charge(principal: Decimal, charge_type: ChargeType, value: Decimal) -> Decimal

# domain/entities.py  (dataclass(slots=True), mutables)
class InstallmentStatus(StrEnum): PENDING="pending"; PAID="paid"
class PlanStatus(StrEnum): ACTIVE="active"; COMPLETED="completed"; CANCELLED="cancelled"
@dataclass Installment: number:int; month:date; amount:Decimal;
    paid_amount:Decimal=0; overpaid_amount:Decimal=0;
    status:InstallmentStatus=PENDING; paid_on:date|None=None;
    source_account_id:UUID|None=None; id:UUID=uuid4()
    def pay(self, amount: Decimal, paid_on: date, account_id: UUID | None) -> None
    def unpay(self) -> Decimal                    # devuelve lo que se había pagado
@dataclass Plan: user_id; debt_id; kind:PlanKind; description:str; principal:Decimal;
    charge:Decimal; term_months:int; monthly_share:Decimal; installments:list[Installment];
    purchase_date:date|None=None; annual_rate:Decimal|None=None;
    method:InterestMethod|None=None; charge_type:ChargeType|None=None;
    charge_value:Decimal|None=None; status:PlanStatus=ACTIVE; id:UUID=uuid4()
    @property total_to_pay -> Decimal             # suma de installments[].amount
    @classmethod def build(cls, *, user_id, debt_id, kind, description, principal, charge,
                           amounts: list[Decimal], first_month: date, **terms) -> "Plan"
    def installment(self, installment_id: UUID) -> Installment   # NotFound si no es suyo
    def pending_in(self, month: date) -> list[Installment]
    def refresh_status(self) -> None              # ACTIVE <-> COMPLETED según pendientes
    def cancel(self) -> None                      # Conflict si hay alguno pagado
    def edit_installment(self, installment_id: UUID, amount: Decimal, month: date) -> None

def next_monthly_payment(current: Decimal, delta: Decimal, total_debt: Decimal) -> Decimal
    # max(0, min(current + delta, total_debt)): nunca rompe V2 de Deudas

# domain/repositories.py
@dataclass(frozen=True) CalendarEntry: debt_id; plan_id; description:str; installment:Installment
class MonthlyPaymentRepository(ABC):
    def add(self, plan: Plan) -> None
    def save(self, plan: Plan) -> None
    def get(self, user_id: UUID, plan_id: UUID) -> Plan | None
    def get_by_installment(self, user_id: UUID, installment_id: UUID) -> Plan | None
    def list(self, user_id: UUID, debt_id: UUID | None, status: PlanStatus | None) -> list[Plan]
    def calendar(self, user_id: UUID, start: date, end: date,
                 debt_id: UUID | None) -> list[CalendarEntry]
```

Reglas que pinan los tests:
- `split_evenly`: cuota = `(total / term)` redondeada; los primeros `term-1` llevan esa cuota y el último lleva `total - suma`.
- `purchase_amounts`: con tasa 0 → `split_evenly(principal)`. `french` → cuota de `calculate_amortization(principal, annual_rate/100/12, term, <cualquier fecha>, "fixed_payment")`; los renglones salen de su `payment` y el último se ajusta para que la suma sea igual a la suma del calendario. `flat` → `split_evenly(principal + principal × annual_rate/100/12 × term)`. Con tasa > 0 y sin método → `MonthlyPaymentValidationError`.
- `deferral_charge`: `AMOUNT` → `value`; `PERCENT` → `principal × value / 100` redondeado.
- `Plan.build` valida: descripción no vacía y ≤ 120 caracteres, 1 ≤ term ≤ 120, montos > 0 y tasa entre 0 y 500. Numera desde 1, `month = add_months(first_month, i)` y `monthly_share = amounts[0]`.
- `Installment.pay`: si ya está pagado → Conflict; si `amount <= 0` → Validation; `overpaid_amount = max(0, amount - self.amount)`.
- `edit_installment`: solo en `MANUAL` y en renglones `PENDING`; si no → Conflict.

- [ ] **Step 1: Tests que fallan** (`test_schedule.py`)

```python
def test_split_evenly_puts_cents_residue_on_last_installment():
    assert split_evenly(Decimal("1000"), 3) == [Decimal("333.33"), Decimal("333.33"), Decimal("333.34")]

def test_purchase_amounts_flat_adds_simple_interest():
    amounts = purchase_amounts(Decimal("1200"), 12, Decimal("12"), InterestMethod.FLAT)
    assert sum(amounts) == Decimal("1344.00") and amounts[0] == Decimal("112.00")

def test_purchase_amounts_french_matches_fixed_payment():
    amounts = purchase_amounts(Decimal("10000"), 12, Decimal("24"), InterestMethod.FRENCH)
    assert amounts[0] == Decimal("945.60") and len(amounts) == 12

def test_purchase_amounts_with_rate_and_no_method_raises():
    with pytest.raises(MonthlyPaymentValidationError):
        purchase_amounts(Decimal("1000"), 3, Decimal("10"), None)

def test_deferral_charge_percent():
    assert deferral_charge(Decimal("5000"), ChargeType.PERCENT, Decimal("3.5")) == Decimal("175.00")

def test_add_months_rolls_year():
    assert add_months(date(2026, 12, 1), 1) == date(2027, 1, 1)
```

`test_entities.py`: `test_build_numbers_months_from_first_month` (dic-2026 con 3 renglones → dic, ene, feb), `test_build_rejects_term_over_120`, `test_pay_records_overpaid_amount` (renglón de 500 pagado con 600 → overpaid 100), `test_pay_twice_raises_conflict`, `test_unpay_returns_paid_amount_and_resets`, `test_refresh_status_completes_when_all_paid`, `test_cancel_with_paid_installment_raises_conflict`, `test_edit_installment_only_manual_pending`, `test_installment_of_other_plan_raises_not_found`, `test_next_monthly_payment_clamps_to_total_debt` (`next_monthly_payment(2000, 500, 2100) == 2100`, `next_monthly_payment(300, -500, 9000) == 0`).

- [ ] **Step 2:** `uv run pytest tests/unit/modules/monthly_payments -q` → FAIL (ImportError).
- [ ] **Step 3:** Implementa los archivos con las firmas de arriba. El dominio solo importa stdlib y `app.shared.domain`.
- [ ] **Step 4:** Los tests pasan. Revisa `uv run mypy src` y `uv run ruff check .`.
- [ ] **Step 5:** Commit `"monthly_payments: dominio (planes, renglones, cálculo)"`. **Pausa: visto bueno del usuario.**

---

## Entrega 2 — Aplicación

### Task 3: Puertos, DTOs y creación de planes

**Files:**
- Create: `application/__init__.py`, `application/ports.py`, `application/dtos.py`, `application/services.py`, `application/use_cases/__init__.py`, `use_cases/create_manual_plan.py`, `create_purchase_plan.py`, `create_deferral_plan.py`
- Test: `tests/unit/modules/monthly_payments/fakes.py`, `test_create_plans.py`

**Interfaces:**
- Consumes: Task 2 completa.
- Produces:

```python
# ports.py
@dataclass(frozen=True, slots=True) DebtSnapshot: id; name:str; total_debt:Decimal;
    monthly_payment:Decimal; credit_total:Decimal|None
class DebtGateway(Protocol):
    def get_for_update(self, user_id: UUID, debt_id: UUID) -> DebtSnapshot   # NotFound
    def set_total_debt(self, user_id: UUID, debt_id: UUID, value: Decimal) -> None  # Conflict si V1
    def set_monthly_payment(self, user_id: UUID, debt_id: UUID, value: Decimal) -> None
    def names(self, user_id: UUID) -> dict[UUID, str]
class AccountGateway(Protocol):
    def withdraw(self, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, label: str) -> None
    def deposit(self, user_id: UUID, account_id: UUID, amount: Decimal, paid_on: date, label: str) -> None
class Clock(Protocol):
    def today(self) -> date

# dtos.py (frozen dataclasses)
ManualPlanInput(user_id, debt_id, description, rows: tuple[tuple[date, Decimal], ...])
PurchasePlanInput(user_id, debt_id, description, total, term_months, purchase_date,
                  annual_rate=Decimal(0), method=None, first_month=None)
DeferralPlanInput(user_id, debt_id, description, principal, term_months,
                  charge_type, charge_value, first_month=None)
PaymentInput(user_id, installment_id, paid_on, amount=None, source_account_id=None)
MonthPaymentInput(user_id, debt_id, month, paid_on, source_account_id=None)

# services.py
def require_plan(repo, user_id, *, plan_id=None, installment_id=None) -> Plan   # NotFound
def adjust_debt(debts: DebtGateway, user_id, debt_id, *, total_delta: Decimal,
                monthly_delta: Decimal) -> None
    # total = max(0, total + total_delta); luego monthly con next_monthly_payment
```

Casos de uso (un `execute(data) -> Plan` cada uno; constructor `(repo, debts, uow, clock)`):
- **Manual:** valida que haya ≥ 1 renglón y que la deuda exista. **No** llama a `adjust_debt`. Los renglones se ordenan por mes.
- **Compra:** si `purchase_date > today` → Validation. `first_month` por defecto = `add_months(month_start(purchase_date), 1)`, y no puede ser anterior al mes de compra. `adjust_debt(total_delta=total_to_pay, monthly_delta=monthly_share)`.
- **Diferido:** si `principal > snapshot.total_debt` → Validation. `charge = deferral_charge(...)`. `first_month` por defecto = mes siguiente a `today`. `adjust_debt(total_delta=charge, monthly_delta=monthly_share)`.
- Todos: `with uow:` → `repo.add(plan)` → `uow.commit()`.

`fakes.py`: `InMemoryPlanRepository`, `FakeDebtGateway` (dict de snapshots; `set_total_debt` lanza `MonthlyPaymentConflictError` si supera `credit_total`), `FakeAccountGateway` (saldos; `withdraw` lanza `MonthlyPaymentConflictError("Saldo insuficiente")`), `FixedClock`. Reutiliza `tests.fakes.FakeUnitOfWork`.

- [ ] **Step 1: Tests que fallan** (`test_create_plans.py`, deuda NU: total 10 000, mensual 2 000, crédito 50 000, hoy 2026-12-19)
  - `test_create_purchase_raises_debt_by_total_and_monthly_by_share`: compra de 1 200 a 3 meses sin intereses → deuda 11 200, mensual 2 400, primer mes 2027-01-01, commits == 1.
  - `test_create_purchase_over_credit_limit_does_not_commit`: compra de 45 000 → Conflict, commits == 0, repo vacío.
  - `test_create_purchase_future_date_raises_validation`.
  - `test_create_deferral_adds_only_charge`: difiere 6 000 a 6 meses con cargo de 3 % → deuda 10 180, renglones que suman 6 180.
  - `test_create_deferral_more_than_debt_raises_validation` (Review Focus 3).
  - `test_create_manual_does_not_touch_debt`: deuda y mensual sin cambios.
  - `test_create_plan_unknown_debt_raises_not_found`.
- [ ] **Step 2:** `uv run pytest tests/unit/modules/monthly_payments/test_create_plans.py -q` → FAIL.
- [ ] **Step 3:** Implementa con las firmas de arriba.
- [ ] **Step 4:** Los tests pasan. Revisa mypy y ruff.
- [ ] **Step 5:** Commit `"monthly_payments: casos de uso de creación"`.

### Task 4: Pagar, pagar mes, desmarcar, cancelar, editar

**Files:**
- Create: `use_cases/pay_installment.py`, `pay_month.py`, `unpay_installment.py`, `cancel_plan.py`, `update_installment.py`
- Test: `tests/unit/modules/monthly_payments/test_payments.py`

**Interfaces:**
- Consumes: Task 3 (`PaymentInput`, `MonthPaymentInput`, `adjust_debt`, puertos, fakes).
- Produces: constructores `(repo, debts, accounts, uow, clock)`. Los de cancelar y editar no reciben `accounts`.
  - `PayInstallmentUseCase.execute(PaymentInput) -> Plan`
  - `PayMonthUseCase.execute(MonthPaymentInput) -> list[Plan]`
  - `UnpayInstallmentUseCase.execute(user_id, installment_id) -> Plan`
  - `CancelPlanUseCase.execute(user_id, plan_id) -> None`
  - `UpdateInstallmentUseCase.execute(user_id, installment_id, amount, month) -> Plan`

Orden dentro de `with uow:` (pagar): `require_plan` → `debts.get_for_update` → `installment.pay` → **`accounts.withdraw` primero** (si viene cuenta; label `f"Mensualidad: {plan.description}"`) → `adjust_debt(total_delta=-paid, monthly_delta=-plan.monthly_share if plan quedó COMPLETED else 0)` → `repo.save` → `commit`. `paid_on > today` → Validation; `amount` por defecto = `installment.amount`.
- **Pagar mes:** junta `plan.pending_in(month)` de los planes `ACTIVE` de esa deuda. Si no hay pendientes → Conflict. Hace **un** `withdraw` por la suma (label `f"Mensualidades {month:%Y-%m}"`) y paga cada renglón por su monto.
- **Desmarcar:** `unpay` → `deposit` si había cuenta → `adjust_debt(+paid, +monthly_share si el plan pasa de COMPLETED a ACTIVE)`.
- **Cancelar:** `plan.cancel()` → revierte lo que sumó al crear: compra `-total_to_pay`, diferido `-charge`, manual nada; `monthly_delta = -monthly_share` (salvo manual).
- **Editar:** `plan.edit_installment` y `save`, sin efecto en la deuda.

- [ ] **Step 1: Tests que fallan**
  - `test_pay_installment_lowers_debt_and_withdraws_from_account`: deuda −400, cuenta −400, commits == 1.
  - `test_pay_installment_without_account_only_lowers_debt`: saldos de cuentas sin cambios.
  - `test_pay_installment_insufficient_funds_keeps_debt` (Review Focus 2): Conflict, deuda sin cambio, commits == 0.
  - `test_pay_installment_overpaid_lowers_debt_by_full_amount` (Review Focus 4).
  - `test_pay_installment_twice_raises_conflict`.
  - `test_pay_last_installment_completes_plan_and_lowers_monthly`.
  - `test_pay_installment_other_user_raises_not_found` (Review Focus 5).
  - `test_pay_month_pays_all_pending_with_single_withdrawal`: 2 planes con renglón en ene-2027 → 1 retiro por la suma, ambos `PAID`.
  - `test_pay_month_without_pending_raises_conflict`.
  - `test_unpay_restores_debt_and_refunds_account`.
  - `test_cancel_purchase_reverts_debt_and_monthly`.
  - `test_cancel_deferral_reverts_only_charge`.
  - `test_update_installment_on_purchase_raises_conflict`.
- [ ] **Step 2:** FAIL. **Step 3:** Implementa. **Step 4:** PASS + mypy/ruff.
- [ ] **Step 5:** Commit `"monthly_payments: pagos, cancelación y edición"`.

### Task 5: Consultas (listar, detalle, calendario)

**Files:**
- Create: `use_cases/list_plans.py`, `get_plan.py`, `get_calendar.py`; agrega a `dtos.py` las salidas del calendario
- Test: `tests/unit/modules/monthly_payments/test_queries.py`

**Interfaces (Produces):**

```python
@dataclass(frozen=True) CalendarDebtOutput: debt_id; debt_name:str; total:Decimal; paid:Decimal;
    entries: tuple[CalendarEntry, ...]
@dataclass(frozen=True) CalendarMonthOutput: month:date; total:Decimal; paid:Decimal; pending:Decimal;
    debts: tuple[CalendarDebtOutput, ...]
GetCalendarUseCase(repo, debts).execute(user_id, start: date, end: date, debt_id: UUID | None)
    -> list[CalendarMonthOutput]          # un elemento por mes del rango, aunque esté vacío
ListPlansUseCase(repo).execute(user_id, debt_id, status) -> list[Plan]
GetPlanUseCase(repo).execute(user_id, plan_id) -> Plan
```

Excluye los planes `CANCELLED` del calendario. Si `end < start` o el rango pasa de 24 meses → Validation. Toma los nombres de las deudas de `debts.names(user_id)`.

- [ ] **Step 1: Tests que fallan:** `test_calendar_groups_by_month_and_debt` (totales por mes y deuda, nombre "NU"), `test_calendar_includes_empty_months`, `test_calendar_excludes_cancelled_plans`, `test_calendar_range_over_24_months_raises`, `test_get_plan_other_user_raises_not_found`.
- [ ] **Step 2–4:** FAIL → implementa → PASS + mypy/ruff.
- [ ] **Step 5:** Commit `"monthly_payments: consultas y calendario"`. **Pausa: visto bueno del usuario.**

---

## Entrega 3 — Infraestructura y API

### Task 6: Persistencia y adaptadores

**Files:**
- Modify: `src/app/modules/liabilities/public_api.py` (agrega `list_debt_names(session, user_id) -> dict[UUID, str]` con las deudas no archivadas)
- Create: `infrastructure/__init__.py`, `infrastructure/models.py`, `mappers.py`, `repositories.py`, `gateways.py`, `clock.py`
- Create: `migrations/versions/0005_monthly_payments.py` (`down_revision = "0004_auth_revoked_tokens"`)
- Modify: `migrations/env.py` (importa los modelos)
- Test: `tests/integration/modules/monthly_payments/test_repository.py`, `test_gateways.py`; `tests/unit/modules/liabilities/test_public.py` (+1 test)

**Interfaces:**
- Consumes: puertos y entidades de las Tasks 2–3.
- Produces: `MonthlyPaymentPlanModel` (`monthly_payment_plans`), `MonthlyPaymentInstallmentModel` (`monthly_payment_installments`, FK `plan_id` con `ondelete=CASCADE`, `UniqueConstraint(plan_id, number)`, índice `(user_id, month)`), `SqlAlchemyMonthlyPaymentRepository(session)`, `SqlAlchemyDebtGateway(session)`, `SqlAlchemyAccountGateway(session)`, `MexicoCityClock`.
- `relationship()` entre plan y renglones está permitida (mismo módulo); cárgala con `selectinload`. `source_account_id` sin FK, para no acoplarse a las tablas de Mi dinero.
- `CheckConstraint`: `term_months BETWEEN 1 AND 120`, `amount > 0`, `kind IN (...)`, `status IN (...)`.
- `SqlAlchemyDebtGateway` traduce los errores de `liabilities.public_api`: `AccountNotFoundError` → `MonthlyPaymentNotFoundError("La deuda no existe")`, `CreditLimitExceededError` → `MonthlyPaymentConflictError(f"Crédito disponible insuficiente: {e.available_credit}")`, `MonthlyPaymentExceedsDebtError` / `ValueError` → `MonthlyPaymentValidationError`.
- `SqlAlchemyAccountGateway.withdraw` / `deposit` llaman a `record_liability_payment` / `reverse_liability_payment` con `debt_name=label`.
- `clock.py`: `MexicoCityClock.today()` con `ZoneInfo("America/Mexico_City")`, con el comentario `# shortcut: zona fija; usar la zona del usuario cuando exista en su perfil`.

- [ ] **Step 1: Tests que fallan** (SQLite en memoria; usa el fixture de `tests/unit/modules/liabilities/test_public.py` como modelo)
  - `test_repository_roundtrip_keeps_installments_in_order`
  - `test_repository_get_by_installment_scoped_to_user`
  - `test_repository_calendar_filters_range_and_debt`
  - `test_debt_gateway_translates_credit_limit_to_conflict`
  - `test_account_gateway_withdraw_creates_debt_payment_transaction`
  - `test_list_debt_names_excludes_archived_and_other_users`
- [ ] **Step 2:** FAIL. **Step 3:** Implementa los modelos, el repo, los gateways y la migración (escrita a mano, como `0004`).
- [ ] **Step 4:** PASS + mypy/ruff. Con Docker arriba: `docker compose exec api alembic upgrade head`, luego `alembic downgrade -1` y `alembic upgrade head`, sin errores.
- [ ] **Step 5:** Commit `"monthly_payments: persistencia, gateways y migración 0005"`.

### Task 7: API y cableado

**Files:**
- Create: `presentation/__init__.py`, `presentation/schemas.py`, `dependencies.py`, `router.py`, `src/app/modules/monthly_payments/public_api.py` (vacío con docstring: hoy nadie lo consume, YAGNI)
- Modify: `src/app/main.py` (registra `router`), `pyproject.toml` (agrega `app.modules.monthly_payments` a los 4 contratos de import-linter)
- Test: `tests/e2e/test_monthly_payments.py`

**Interfaces:**
- Consumes: todos los casos de uso; `CurrentUserDep` de `app.modules.auth.public_api`.
- Produces: `router = APIRouter(prefix="/monthly-payments", tags=["Pagos mensuales"])` con las rutas del spec §7. Los endpoints son `def` síncronos, como el resto del repo.
- Schemas: `ManualPlanCreateRequest`, `PurchasePlanCreateRequest`, `DeferralPlanCreateRequest`, `InstallmentUpdateRequest`, `InstallmentPaymentRequest {paid_on, amount?, source_account_id?}`, `MonthPaymentRequest {paid_on, source_account_id?}`, `PlanResponse` (incluye `installments`, `total_to_pay`), `CalendarMonthResponse`. Todos los requests con `extra="forbid"`. Los meses en formato `YYYY-MM` se validan con un tipo anotado `Month` (regex `^\d{4}-(0[1-9]|1[0-2])$` → `date(y, m, 1)`).
- Códigos: creación 201, cancelar y desmarcar 204, el resto 200.
- La descripción de `POST /installments/{id}/payment` dice: *"Registra aquí las mensualidades; el pago de ciclo de Deudas es para abonos sueltos. Usar ambos para la misma mensualidad descuenta dos veces."*

- [ ] **Step 1: Tests e2e que fallan** (fixtures `client` y `auth_headers`; crea la tarjeta y la cuenta como en `test_liabilities.py`)
  - `test_purchase_plan_flow_updates_debt_and_account`: crear compra → `GET /debts` refleja el nuevo total → pagar el renglón 1 desde la cuenta → el saldo de la cuenta baja → desmarcar → todo vuelve a como estaba.
  - `test_pay_month_endpoint_pays_all_rows`
  - `test_calendar_endpoint_returns_months`
  - `test_deferral_over_debt_returns_422_error_format`: valida `{"error": {"code": ...}}`.
  - `test_other_user_installment_returns_404`
  - `test_monthly_payments_without_token_returns_401`
- [ ] **Step 2:** FAIL. **Step 3:** Implementa siguiendo el patrón de `liabilities/presentation`.
- [ ] **Step 4:** `uv run pytest -q`, `uv run mypy src`, `uv run ruff check .`, `uv run lint-imports` y `uv run python scripts/validate_structure.py` → todo en verde.
- [ ] **Step 5:** Commit `"monthly_payments: API y registro en main"`. **Pausa: visto bueno del usuario.**

---

## Entrega 4 — Retiro del MSI viejo

### Task 8: Quitar `/cards/{id}/installment-plans` y documentar

**Files:**
- Modify: `liabilities/presentation/cards_router.py` (borra los 2 endpoints), `presentation/dependencies.py`, `presentation/schemas.py` (borra el cableado y los schemas de installment plan)
- Delete: `liabilities/application/use_cases/create_installment_plan.py`, `list_installment_plans.py`
- Modify: `liabilities/domain/repositories.py` e `infrastructure/repositories.py` (borra `create_installment_plan` y `list_installment_plans`). **Conserva** `InstallmentPlanRecord` y la tabla, porque `debt_payments.installment_plan_id` las referencia.
- Modify: `tests/e2e/test_liabilities.py` (`test_card_settings_and_installment_plans` → quita la parte de los planes y renómbralo `test_card_settings`), `docs/ARQUITECTURA.md` (agrega el módulo en "Límites de módulos")

- [ ] **Step 1:** `grep -rn "installment_plan" src tests` → enumera todos los usos y borra solo los de los endpoints MSI.
- [ ] **Step 2:** Ajusta el test e2e. Agrega `test_old_installment_endpoint_is_gone` (`GET /cards/{id}/installment-plans` → 404 o 405).
- [ ] **Step 3:** Toda la suite y las herramientas de la Task 7, Step 4 → en verde.
- [ ] **Step 4:** Commit `"liabilities: retirar MSI básico en favor de monthly_payments"`.
