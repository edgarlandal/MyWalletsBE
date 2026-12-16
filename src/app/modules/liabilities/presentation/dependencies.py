"""Cableado de los casos de uso de deudas con sus adaptadores concretos."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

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
from app.modules.liabilities.application.use_cases.get_current_cycle import GetCurrentCycleUseCase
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
from app.modules.liabilities.application.use_cases.register_payment import RegisterPaymentUseCase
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
from app.modules.liabilities.infrastructure.clock import SystemClock
from app.modules.liabilities.infrastructure.repositories import SqlAlchemyLiabilityRepository
from app.shared.infrastructure.database import get_db
from app.shared.infrastructure.unit_of_work import SqlAlchemyUnitOfWork

SessionDep = Annotated[Session, Depends(get_db)]


def get_list_debts(session: SessionDep) -> ListDebtsUseCase:
    return ListDebtsUseCase(
        SqlAlchemyLiabilityRepository(session), SystemClock(), SqlAlchemyUnitOfWork(session)
    )


def get_debt(session: SessionDep) -> GetDebtUseCase:
    return GetDebtUseCase(SqlAlchemyLiabilityRepository(session))


def get_debt_detail(session: SessionDep) -> GetDebtDetailUseCase:
    return GetDebtDetailUseCase(
        SqlAlchemyLiabilityRepository(session), SystemClock(), SqlAlchemyUnitOfWork(session)
    )


def get_create_debt(session: SessionDep) -> CreateDebtUseCase:
    return CreateDebtUseCase(
        SqlAlchemyLiabilityRepository(session), SystemClock(), SqlAlchemyUnitOfWork(session)
    )


def get_update_debt(session: SessionDep) -> UpdateDebtUseCase:
    return UpdateDebtUseCase(
        SqlAlchemyLiabilityRepository(session), SystemClock(), SqlAlchemyUnitOfWork(session)
    )


def get_archive_debt(session: SessionDep) -> ArchiveDebtUseCase:
    return ArchiveDebtUseCase(SqlAlchemyLiabilityRepository(session), SqlAlchemyUnitOfWork(session))


def get_current_cycle(session: SessionDep) -> GetCurrentCycleUseCase:
    return GetCurrentCycleUseCase(
        SqlAlchemyLiabilityRepository(session), SystemClock(), SqlAlchemyUnitOfWork(session)
    )


def get_list_cycles(session: SessionDep) -> ListCyclesUseCase:
    return ListCyclesUseCase(SqlAlchemyLiabilityRepository(session), SystemClock())


def get_set_statement(session: SessionDep) -> SetStatementUseCase:
    return SetStatementUseCase(
        SqlAlchemyLiabilityRepository(session), SystemClock(), SqlAlchemyUnitOfWork(session)
    )


def get_register_payment(session: SessionDep) -> RegisterPaymentUseCase:
    return RegisterPaymentUseCase(
        SqlAlchemyLiabilityRepository(session), SystemClock(), SqlAlchemyUnitOfWork(session)
    )


def get_list_payments(session: SessionDep) -> ListPaymentsUseCase:
    return ListPaymentsUseCase(SqlAlchemyLiabilityRepository(session))


def get_update_payment(session: SessionDep) -> UpdatePaymentUseCase:
    return UpdatePaymentUseCase(
        SqlAlchemyLiabilityRepository(session), SystemClock(), SqlAlchemyUnitOfWork(session)
    )


def get_void_payment(session: SessionDep) -> VoidPaymentUseCase:
    return VoidPaymentUseCase(SqlAlchemyLiabilityRepository(session), SqlAlchemyUnitOfWork(session))


def get_apply_credit_balance(session: SessionDep) -> ApplyCreditBalanceUseCase:
    return ApplyCreditBalanceUseCase(
        SqlAlchemyLiabilityRepository(session), SystemClock(), SqlAlchemyUnitOfWork(session)
    )


def get_reminder_settings_use_case(session: SessionDep) -> GetReminderSettingsUseCase:
    return GetReminderSettingsUseCase(SqlAlchemyLiabilityRepository(session))


def get_save_reminder_settings(session: SessionDep) -> SaveReminderSettingsUseCase:
    return SaveReminderSettingsUseCase(
        SqlAlchemyLiabilityRepository(session), SqlAlchemyUnitOfWork(session)
    )


def get_generate_notifications(session: SessionDep) -> GenerateNotificationsUseCase:
    return GenerateNotificationsUseCase(
        SqlAlchemyLiabilityRepository(session), SystemClock(), SqlAlchemyUnitOfWork(session)
    )


def get_list_notifications(session: SessionDep) -> ListNotificationsUseCase:
    return ListNotificationsUseCase(SqlAlchemyLiabilityRepository(session))


def get_mark_notification_read(session: SessionDep) -> MarkNotificationReadUseCase:
    return MarkNotificationReadUseCase(
        SqlAlchemyLiabilityRepository(session), SqlAlchemyUnitOfWork(session)
    )


def get_snooze_notification(session: SessionDep) -> SnoozeNotificationUseCase:
    return SnoozeNotificationUseCase(
        SqlAlchemyLiabilityRepository(session), SystemClock(), SqlAlchemyUnitOfWork(session)
    )


def get_list_installment_plans(session: SessionDep) -> ListInstallmentPlansUseCase:
    return ListInstallmentPlansUseCase(SqlAlchemyLiabilityRepository(session))


def get_create_installment_plan(session: SessionDep) -> CreateInstallmentPlanUseCase:
    return CreateInstallmentPlanUseCase(
        SqlAlchemyLiabilityRepository(session), SqlAlchemyUnitOfWork(session)
    )


def get_amortization() -> GetAmortizationUseCase:
    return GetAmortizationUseCase()


ListDebtsDep = Annotated[ListDebtsUseCase, Depends(get_list_debts)]
GetDebtDep = Annotated[GetDebtUseCase, Depends(get_debt)]
GetDebtDetailDep = Annotated[GetDebtDetailUseCase, Depends(get_debt_detail)]
CreateDebtDep = Annotated[CreateDebtUseCase, Depends(get_create_debt)]
UpdateDebtDep = Annotated[UpdateDebtUseCase, Depends(get_update_debt)]
ArchiveDebtDep = Annotated[ArchiveDebtUseCase, Depends(get_archive_debt)]
GetCurrentCycleDep = Annotated[GetCurrentCycleUseCase, Depends(get_current_cycle)]
ListCyclesDep = Annotated[ListCyclesUseCase, Depends(get_list_cycles)]
SetStatementDep = Annotated[SetStatementUseCase, Depends(get_set_statement)]
RegisterPaymentDep = Annotated[RegisterPaymentUseCase, Depends(get_register_payment)]
ListPaymentsDep = Annotated[ListPaymentsUseCase, Depends(get_list_payments)]
UpdatePaymentDep = Annotated[UpdatePaymentUseCase, Depends(get_update_payment)]
VoidPaymentDep = Annotated[VoidPaymentUseCase, Depends(get_void_payment)]
ApplyCreditBalanceDep = Annotated[ApplyCreditBalanceUseCase, Depends(get_apply_credit_balance)]
GetReminderSettingsDep = Annotated[
    GetReminderSettingsUseCase, Depends(get_reminder_settings_use_case)
]
SaveReminderSettingsDep = Annotated[
    SaveReminderSettingsUseCase, Depends(get_save_reminder_settings)
]
GenerateNotificationsDep = Annotated[
    GenerateNotificationsUseCase, Depends(get_generate_notifications)
]
ListNotificationsDep = Annotated[ListNotificationsUseCase, Depends(get_list_notifications)]
MarkNotificationReadDep = Annotated[
    MarkNotificationReadUseCase, Depends(get_mark_notification_read)
]
SnoozeNotificationDep = Annotated[SnoozeNotificationUseCase, Depends(get_snooze_notification)]
ListInstallmentPlansDep = Annotated[
    ListInstallmentPlansUseCase, Depends(get_list_installment_plans)
]
CreateInstallmentPlanDep = Annotated[
    CreateInstallmentPlanUseCase, Depends(get_create_installment_plan)
]
GetAmortizationDep = Annotated[GetAmortizationUseCase, Depends(get_amortization)]
