"""Cableado de los casos de uso de Pagos Mensuales con sus adaptadores."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.monthly_payments.application.use_cases.cancel_plan import CancelPlanUseCase
from app.modules.monthly_payments.application.use_cases.create_deferral_plan import (
    CreateDeferralPlanUseCase,
)
from app.modules.monthly_payments.application.use_cases.create_manual_plan import (
    CreateManualPlanUseCase,
)
from app.modules.monthly_payments.application.use_cases.create_purchase_plan import (
    CreatePurchasePlanUseCase,
)
from app.modules.monthly_payments.application.use_cases.get_calendar import GetCalendarUseCase
from app.modules.monthly_payments.application.use_cases.get_plan import GetPlanUseCase
from app.modules.monthly_payments.application.use_cases.list_plans import ListPlansUseCase
from app.modules.monthly_payments.application.use_cases.pay_installment import (
    PayInstallmentUseCase,
)
from app.modules.monthly_payments.application.use_cases.pay_month import PayMonthUseCase
from app.modules.monthly_payments.application.use_cases.unpay_installment import (
    UnpayInstallmentUseCase,
)
from app.modules.monthly_payments.application.use_cases.update_installment import (
    UpdateInstallmentUseCase,
)
from app.modules.monthly_payments.infrastructure.clock import MexicoCityClock
from app.modules.monthly_payments.infrastructure.gateways import (
    SqlAlchemyAccountGateway,
    SqlAlchemyDebtGateway,
)
from app.modules.monthly_payments.infrastructure.repositories import (
    SqlAlchemyMonthlyPaymentRepository,
)
from app.shared.infrastructure.database import get_db
from app.shared.infrastructure.unit_of_work import SqlAlchemyUnitOfWork

SessionDep = Annotated[Session, Depends(get_db)]


def _repo(session: Session) -> SqlAlchemyMonthlyPaymentRepository:
    return SqlAlchemyMonthlyPaymentRepository(session)


def get_create_manual(session: SessionDep) -> CreateManualPlanUseCase:
    return CreateManualPlanUseCase(
        _repo(session),
        SqlAlchemyDebtGateway(session),
        SqlAlchemyUnitOfWork(session),
        MexicoCityClock(),
    )


def get_create_purchase(session: SessionDep) -> CreatePurchasePlanUseCase:
    return CreatePurchasePlanUseCase(
        _repo(session),
        SqlAlchemyDebtGateway(session),
        SqlAlchemyUnitOfWork(session),
        MexicoCityClock(),
    )


def get_create_deferral(session: SessionDep) -> CreateDeferralPlanUseCase:
    return CreateDeferralPlanUseCase(
        _repo(session),
        SqlAlchemyDebtGateway(session),
        SqlAlchemyUnitOfWork(session),
        MexicoCityClock(),
    )


def get_pay_installment(session: SessionDep) -> PayInstallmentUseCase:
    return PayInstallmentUseCase(
        _repo(session),
        SqlAlchemyDebtGateway(session),
        SqlAlchemyAccountGateway(session),
        SqlAlchemyUnitOfWork(session),
        MexicoCityClock(),
    )


def get_pay_month(session: SessionDep) -> PayMonthUseCase:
    return PayMonthUseCase(
        _repo(session),
        SqlAlchemyDebtGateway(session),
        SqlAlchemyAccountGateway(session),
        SqlAlchemyUnitOfWork(session),
        MexicoCityClock(),
    )


def get_unpay_installment(session: SessionDep) -> UnpayInstallmentUseCase:
    return UnpayInstallmentUseCase(
        _repo(session),
        SqlAlchemyDebtGateway(session),
        SqlAlchemyAccountGateway(session),
        SqlAlchemyUnitOfWork(session),
        MexicoCityClock(),
    )


def get_cancel_plan(session: SessionDep) -> CancelPlanUseCase:
    return CancelPlanUseCase(
        _repo(session), SqlAlchemyDebtGateway(session), SqlAlchemyUnitOfWork(session)
    )


def get_update_installment(session: SessionDep) -> UpdateInstallmentUseCase:
    return UpdateInstallmentUseCase(
        _repo(session), SqlAlchemyDebtGateway(session), SqlAlchemyUnitOfWork(session)
    )


def get_list_plans(session: SessionDep) -> ListPlansUseCase:
    return ListPlansUseCase(_repo(session))


def get_get_plan(session: SessionDep) -> GetPlanUseCase:
    return GetPlanUseCase(_repo(session))


def get_calendar(session: SessionDep) -> GetCalendarUseCase:
    return GetCalendarUseCase(_repo(session), SqlAlchemyDebtGateway(session))


CreateManualDep = Annotated[CreateManualPlanUseCase, Depends(get_create_manual)]
CreatePurchaseDep = Annotated[CreatePurchasePlanUseCase, Depends(get_create_purchase)]
CreateDeferralDep = Annotated[CreateDeferralPlanUseCase, Depends(get_create_deferral)]
PayInstallmentDep = Annotated[PayInstallmentUseCase, Depends(get_pay_installment)]
PayMonthDep = Annotated[PayMonthUseCase, Depends(get_pay_month)]
UnpayInstallmentDep = Annotated[UnpayInstallmentUseCase, Depends(get_unpay_installment)]
CancelPlanDep = Annotated[CancelPlanUseCase, Depends(get_cancel_plan)]
UpdateInstallmentDep = Annotated[UpdateInstallmentUseCase, Depends(get_update_installment)]
ListPlansDep = Annotated[ListPlansUseCase, Depends(get_list_plans)]
GetPlanDep = Annotated[GetPlanUseCase, Depends(get_get_plan)]
GetCalendarDep = Annotated[GetCalendarUseCase, Depends(get_calendar)]
