"""Caminos felices y de error de cada caso de uso de deudas, con un repositorio stub."""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from tests.fakes import FakeUnitOfWork
from tests.unit.modules.liabilities.test_use_cases import (
    CYCLE_ID,
    DEBT_ID,
    TODAY,
    USER_ID,
    FakeRepository,
    FixedClock,
    cycle_data,
    debt_data,
)

from app.modules.liabilities.application.dtos import ListDebtsQuery, StatementInput
from app.modules.liabilities.application.use_cases.apply_credit_balance import (
    ApplyCreditBalanceUseCase,
)
from app.modules.liabilities.application.use_cases.archive_debt import ArchiveDebtUseCase
from app.modules.liabilities.application.use_cases.create_debt import CreateDebtUseCase
from app.modules.liabilities.application.use_cases.create_installment_plan import (
    CreateInstallmentPlanUseCase,
)
from app.modules.liabilities.application.use_cases.generate_notifications import (
    GenerateNotificationsUseCase,
)
from app.modules.liabilities.application.use_cases.get_amortization import GetAmortizationUseCase
from app.modules.liabilities.application.use_cases.get_current_cycle import (
    GetCurrentCycleUseCase,
)
from app.modules.liabilities.application.use_cases.get_debt import GetDebtUseCase
from app.modules.liabilities.application.use_cases.get_debt_detail import GetDebtDetailUseCase
from app.modules.liabilities.application.use_cases.get_reminder_settings import (
    GetReminderSettingsUseCase,
)
from app.modules.liabilities.application.use_cases.list_cycles import ListCyclesUseCase
from app.modules.liabilities.application.use_cases.list_debts import ListDebtsUseCase
from app.modules.liabilities.application.use_cases.list_installment_plans import (
    ListInstallmentPlansUseCase,
)
from app.modules.liabilities.application.use_cases.list_notifications import (
    ListNotificationsUseCase,
)
from app.modules.liabilities.application.use_cases.list_payments import ListPaymentsUseCase
from app.modules.liabilities.application.use_cases.mark_notification_read import (
    MarkNotificationReadUseCase,
)
from app.modules.liabilities.application.use_cases.register_payment import (
    RegisterPaymentUseCase,
)
from app.modules.liabilities.application.use_cases.save_reminder_settings import (
    SaveReminderSettingsUseCase,
)
from app.modules.liabilities.application.use_cases.set_statement import SetStatementUseCase
from app.modules.liabilities.application.use_cases.snooze_notification import (
    SnoozeNotificationUseCase,
)
from app.modules.liabilities.application.use_cases.update_debt import UpdateDebtUseCase
from app.modules.liabilities.application.use_cases.update_payment import UpdatePaymentUseCase
from app.modules.liabilities.application.use_cases.void_payment import VoidPaymentUseCase
from app.modules.liabilities.domain.entities import DebtData
from app.modules.liabilities.domain.exceptions import (
    LiabilityConflictError,
    LiabilityNotFoundError,
    LiabilityValidationError,
)


class StubRepository(FakeRepository):
    """Devuelve datos fijos; `found=False` simula recursos inexistentes."""

    def __init__(self, found: bool = True) -> None:
        super().__init__()
        self.found = found
        self.calls: list[str] = []

    def _hit(self, name: str, value: object) -> object:
        self.calls.append(name)
        return value if self.found else None

    def list_user_ids_with_debts(self) -> list[UUID]:
        return [USER_ID]

    def list_debts(self, user_id, kinds, status, limit, offset):
        return [self.debt, self.debt], 3

    def get_current_cycle(self, user_id, debt, today):
        return cycle_data()

    def create_debt(self, user_id, values, today, idempotency_key, signature):
        self.calls.append("create_debt")
        return self.debt

    def update_debt(self, user_id, debt_id, values):
        return self._hit("update_debt", self.debt)

    def archive_debt(self, user_id, debt_id):
        return bool(self._hit("archive_debt", True))

    def set_statement(self, user_id, debt_id, cycle_id, balance, minimum, no_interest, today):
        return self._hit("set_statement", cycle_data())

    def list_payments(self, user_id, debt_id, cycle_id):
        return []

    def void_payment(self, user_id, debt_id, payment_id, reason):
        return bool(self._hit("void_payment", True))

    def update_payment(self, user_id, debt_id, payment_id, values):
        return self._hit("update_payment", "payment")

    def apply_credit_balance(self, user_id, debt_id, cycle_id, amount, key, today):
        return self._hit("apply_credit_balance", cycle_data())

    def list_notifications(self, user_id):
        return []

    def mark_notification_read(self, user_id, notification_id):
        return bool(self._hit("mark_notification_read", True))

    def snooze_notification(self, user_id, notification_id, until):
        return bool(self._hit("snooze_notification", True))

    def reminder_settings(self, user_id, debt_id):
        return None

    def save_reminder_settings(self, user_id, debt_id, values):
        return {"debt_id": debt_id, **values}

    def generate_debt_notifications(self, user_id, debt, today):
        return 2

    def list_installment_plans(self, user_id, debt_id):
        return [{"id": "plan"}]

    def create_installment_plan(self, user_id, debt_id, values):
        return {"id": "plan", **values}


def loan() -> DebtData:
    return replace(
        debt_data(),
        kind="auto_loan",
        credit_limit=None,
        statement_day=None,
        due_day=None,
        ordinary_rate=Decimal("0.12"),
        ordinary_rate_unit="annual",
        ordinary_rate_type="nominal",
        term_months=12,
        amortization_method="fixed_payment",
        next_due_date=TODAY + timedelta(days=10),
    )


def deps(repo: StubRepository | None = None) -> tuple[StubRepository, FixedClock, FakeUnitOfWork]:
    return repo or StubRepository(), FixedClock(), FakeUnitOfWork()


def test_list_debts_builds_details_and_next_cursor() -> None:
    page = ListDebtsUseCase(*deps()).execute(USER_ID, ListDebtsQuery(None, None, 2, 0))

    assert (len(page.items), page.total, page.next_cursor) == (2, 3, "2")
    assert page.items[0].cycle == cycle_data()


def test_get_debt_outside_scope_raises_not_found() -> None:
    with pytest.raises(LiabilityNotFoundError):
        GetDebtUseCase(StubRepository()).execute(USER_ID, DEBT_ID, {"auto_loan"})


def test_get_debt_missing_raises_not_found() -> None:
    with pytest.raises(LiabilityNotFoundError):
        GetDebtUseCase(StubRepository()).execute(USER_ID, uuid4())


def test_get_debt_detail_computes_next_dates() -> None:
    detail = GetDebtDetailUseCase(*deps()).execute(USER_ID, debt_data())

    assert detail.next_statement_date == date(2027, 1, 10)
    assert detail.next_due_date == cycle_data().due_date
    assert detail.days_until_due == (cycle_data().due_date - TODAY).days


def test_create_debt_defaults_revolving_and_commits() -> None:
    repo, clock, uow = deps()
    values: dict[str, object] = {
        "name": "NU",
        "kind": "credit_card",
        "credit_limit": Decimal("5000"),
        "current_balance": Decimal("100"),
    }

    CreateDebtUseCase(repo, clock, uow).execute(USER_ID, values, "key-0001")

    assert values["revolving"] is True
    assert uow.commits == 1


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"kind": "boat"}, "Tipo de deuda"),
        ({"last_four_digits": "12a4"}, "cuatro números"),
        ({"statement_day": 40, "due_day": 5}, "entre 1 y 31"),
        ({"statement_day": 5}, "capturarse juntos"),
        ({"ordinary_rate_unit": "annual"}, "requiere valor, unidad, tipo"),
        ({"ordinary_rate": "0.1", "ordinary_rate_unit": "x"}, "unidad y tipo válidos"),
        ({"name": ""}, "nombre"),
        ({"credit_limit": None}, "límite"),
        ({"timezone": "Mars/Base"}, "Zona horaria"),
    ],
)
def test_create_debt_invalid_values_raise(overrides: dict[str, object], message: str) -> None:
    repo, clock, uow = deps()
    values: dict[str, object] = {"name": "NU", "kind": "credit_card", "credit_limit": "5000"}
    values.update(overrides)

    with pytest.raises(LiabilityValidationError, match=message):
        CreateDebtUseCase(repo, clock, uow).execute(USER_ID, values, "key-0001")
    assert "create_debt" not in repo.calls


def test_update_debt_stale_version_raises_conflict() -> None:
    with pytest.raises(LiabilityConflictError):
        UpdateDebtUseCase(*deps()).execute(USER_ID, DEBT_ID, {"expected_version": 9})


def test_update_debt_missing_after_update_raises_not_found() -> None:
    with pytest.raises(LiabilityNotFoundError):
        UpdateDebtUseCase(*deps(StubRepository(found=False))).execute(
            USER_ID, DEBT_ID, {"name": "x"}
        )


@pytest.mark.parametrize("found", [True, False])
def test_archive_debt(found: bool) -> None:
    repo, _, uow = deps(StubRepository(found))
    if found:
        ArchiveDebtUseCase(repo, uow).execute(USER_ID, DEBT_ID)
        assert uow.commits == 1
    else:
        with pytest.raises(LiabilityNotFoundError):
            ArchiveDebtUseCase(repo, uow).execute(USER_ID, DEBT_ID)


def test_get_current_cycle_without_calendar_returns_none() -> None:
    repo = StubRepository()
    repo.debt = loan()

    assert GetCurrentCycleUseCase(*deps(repo)).execute(USER_ID, DEBT_ID) is None


def test_list_cycles_returns_repository_cycles() -> None:
    assert ListCyclesUseCase(StubRepository(), FixedClock()).execute(USER_ID, DEBT_ID)


def test_set_statement_inconsistent_amounts_raise() -> None:
    data = StatementInput(Decimal("100"), Decimal("500"), Decimal("80"))

    with pytest.raises(LiabilityValidationError):
        SetStatementUseCase(*deps()).execute(USER_ID, DEBT_ID, CYCLE_ID, data)


@pytest.mark.parametrize("found", [True, False])
def test_set_statement(found: bool) -> None:
    data = StatementInput(Decimal("1000"), Decimal("100"), Decimal("800"))
    use_case = SetStatementUseCase(*deps(StubRepository(found)))
    if found:
        assert use_case.execute(USER_ID, DEBT_ID, CYCLE_ID, data) == cycle_data()
    else:
        with pytest.raises(LiabilityNotFoundError):
            use_case.execute(USER_ID, DEBT_ID, CYCLE_ID, data)


def test_register_payment_without_cycle_uses_current_cycle() -> None:
    repo = StubRepository()

    RegisterPaymentUseCase(*deps(repo)).execute(
        USER_ID, DEBT_ID, None, {"amount": Decimal("10"), "paid_on": TODAY}, "key-0001"
    )

    assert repo.registered is True


def test_register_payment_loan_without_calendar_raises() -> None:
    repo = StubRepository()
    repo.debt = loan()

    with pytest.raises(LiabilityValidationError, match="calendario"):
        RegisterPaymentUseCase(*deps(repo)).execute(
            USER_ID, DEBT_ID, None, {"amount": Decimal("10"), "paid_on": TODAY}, "key-0001"
        )


@pytest.mark.parametrize(
    ("cycle_id", "values", "error"),
    [
        (uuid4(), {"amount": "10", "paid_on": TODAY}, LiabilityNotFoundError),
        (CYCLE_ID, {"amount": "10", "paid_on": "hoy"}, LiabilityValidationError),
        (CYCLE_ID, {"amount": "0", "paid_on": TODAY}, LiabilityValidationError),
    ],
)
def test_register_payment_invalid_raises(
    cycle_id: UUID, values: dict[str, object], error: type[Exception]
) -> None:
    with pytest.raises(error):
        RegisterPaymentUseCase(*deps()).execute(USER_ID, DEBT_ID, cycle_id, values, "key-0001")


def test_list_payments_checks_debt_exists() -> None:
    with pytest.raises(LiabilityNotFoundError):
        ListPaymentsUseCase(StubRepository()).execute(USER_ID, uuid4(), None)
    assert ListPaymentsUseCase(StubRepository()).execute(USER_ID, DEBT_ID, None) == []


@pytest.mark.parametrize(
    "values",
    [{}, {"amount": Decimal("0")}, {"paid_on": TODAY + timedelta(days=1)}],
)
def test_update_payment_invalid_values_raise(values: dict[str, object]) -> None:
    with pytest.raises(LiabilityValidationError):
        UpdatePaymentUseCase(*deps()).execute(USER_ID, DEBT_ID, uuid4(), values)


@pytest.mark.parametrize("found", [True, False])
def test_update_payment(found: bool) -> None:
    use_case = UpdatePaymentUseCase(*deps(StubRepository(found)))
    if found:
        assert use_case.execute(USER_ID, DEBT_ID, uuid4(), {"paid_on": TODAY}) == "payment"
    else:
        with pytest.raises(LiabilityNotFoundError):
            use_case.execute(USER_ID, DEBT_ID, uuid4(), {"note": "x"})


@pytest.mark.parametrize("found", [True, False])
def test_void_payment(found: bool) -> None:
    repo, _, uow = deps(StubRepository(found))
    if found:
        VoidPaymentUseCase(repo, uow).execute(USER_ID, DEBT_ID, uuid4(), "error")
        assert uow.commits == 1
    else:
        with pytest.raises(LiabilityNotFoundError):
            VoidPaymentUseCase(repo, uow).execute(USER_ID, DEBT_ID, uuid4(), "error")


def test_apply_credit_balance_rules() -> None:
    with pytest.raises(LiabilityValidationError):
        ApplyCreditBalanceUseCase(*deps()).execute(USER_ID, DEBT_ID, CYCLE_ID, Decimal(0), "k")
    with pytest.raises(LiabilityConflictError):
        ApplyCreditBalanceUseCase(*deps(StubRepository(found=False))).execute(
            USER_ID, DEBT_ID, CYCLE_ID, Decimal(1), "key-0001"
        )
    result = ApplyCreditBalanceUseCase(*deps()).execute(
        USER_ID, DEBT_ID, CYCLE_ID, Decimal(1), "key-0001"
    )
    assert result == cycle_data()


def test_reminder_settings_default_and_save() -> None:
    repo, _, uow = deps()

    defaults = GetReminderSettingsUseCase(repo).execute(USER_ID, DEBT_ID)
    saved = SaveReminderSettingsUseCase(repo, uow).execute(USER_ID, DEBT_ID, {"enabled": False})

    assert defaults["statement_offsets"] == [7, 3, 1, 0]
    assert saved["enabled"] is False
    assert uow.commits == 1


def test_generate_notifications_counts_unique_debts_once() -> None:
    repo, clock, uow = deps()

    assert GenerateNotificationsUseCase(repo, clock, uow).execute() == 2
    assert uow.commits == 1


def test_notifications_read_and_snooze() -> None:
    repo, clock, uow = deps()

    assert ListNotificationsUseCase(repo).execute(USER_ID) == []
    MarkNotificationReadUseCase(repo, uow).execute(USER_ID, uuid4())
    SnoozeNotificationUseCase(repo, clock, uow).execute(USER_ID, uuid4(), TODAY + timedelta(1))

    assert repo.calls == ["mark_notification_read", "snooze_notification"]


def test_notifications_errors() -> None:
    repo, clock, uow = deps(StubRepository(found=False))

    with pytest.raises(LiabilityNotFoundError):
        MarkNotificationReadUseCase(repo, uow).execute(USER_ID, uuid4())
    with pytest.raises(LiabilityValidationError):
        SnoozeNotificationUseCase(repo, clock, uow).execute(USER_ID, uuid4(), TODAY)
    with pytest.raises(LiabilityNotFoundError):
        SnoozeNotificationUseCase(repo, clock, uow).execute(USER_ID, uuid4(), TODAY + timedelta(1))


def test_installment_plans() -> None:
    repo, _, uow = deps()
    values: dict[str, object] = {
        "term_months": 12,
        "installment_amount": Decimal("100"),
        "original_amount": Decimal("1200"),
    }

    assert ListInstallmentPlansUseCase(repo).execute(USER_ID, DEBT_ID) == [{"id": "plan"}]
    assert CreateInstallmentPlanUseCase(repo, uow).execute(USER_ID, DEBT_ID, values)["id"] == "plan"


@pytest.mark.parametrize(
    ("kind", "values", "message"),
    [
        ("auto_loan", {}, "solo aplican a tarjetas"),
        ("credit_card", {"term_months": 12}, "Faltan datos"),
        (
            "credit_card",
            {"term_months": 12, "installment_amount": "10", "original_amount": "1200"},
            "no cubren",
        ),
    ],
)
def test_create_installment_plan_invalid_raises(
    kind: str, values: dict[str, object], message: str
) -> None:
    repo, _, uow = deps()
    repo.debt = replace(repo.debt, kind=kind)

    with pytest.raises(LiabilityValidationError, match=message):
        CreateInstallmentPlanUseCase(repo, uow).execute(USER_ID, DEBT_ID, values)


def test_amortization_full_schedule() -> None:
    result = GetAmortizationUseCase().execute(loan())

    assert len(result.items) == 12
    assert result.items[-1].remaining_balance == Decimal("0")
    assert result.missing == []


def test_amortization_missing_inputs_and_covered_term() -> None:
    incomplete = GetAmortizationUseCase().execute(debt_data())
    covered = GetAmortizationUseCase().execute(replace(loan(), payments_made=12))

    assert "term_months" in incomplete.missing
    assert covered.assumptions == ["El plazo capturado ya fue cubierto."]
