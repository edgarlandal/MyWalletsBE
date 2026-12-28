from app.modules.liabilities.domain.entities import DebtData, PaymentData
from app.modules.liabilities.infrastructure.models import DebtPaymentRecord, DebtRecord


def debt_to_data(record: DebtRecord) -> DebtData:
    return DebtData(
        id=record.id,
        user_id=record.user_id,
        name=record.name,
        kind=record.kind,
        revolving=record.revolving,
        issuer_name=record.issuer_name,
        last_four_digits=record.last_four_digits,
        currency=record.currency,
        credit_limit=record.credit_limit,
        original_amount=record.original_amount,
        current_balance=record.current_balance,
        credit_balance=record.credit_balance,
        statement_day=record.statement_day,
        due_day=record.due_day,
        timezone=record.timezone,
        ordinary_rate=record.ordinary_rate,
        ordinary_rate_unit=record.ordinary_rate_unit,
        ordinary_rate_type=record.ordinary_rate_type,
        ordinary_rate_valid_from=record.ordinary_rate_valid_from,
        late_rate=record.late_rate,
        late_rate_unit=record.late_rate_unit,
        late_rate_type=record.late_rate_type,
        late_rate_valid_from=record.late_rate_valid_from,
        cat=record.cat,
        term_months=record.term_months,
        amortization_method=record.amortization_method,
        monthly_payment=record.monthly_payment,
        payments_made=record.payments_made,
        start_date=record.start_date,
        next_due_date=record.next_due_date,
        status=record.status,
        notes=record.notes,
        last_manually_updated_at=record.last_manually_updated_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
        version=record.version,
    )


def payment_to_data(record: DebtPaymentRecord) -> PaymentData:
    return PaymentData(
        id=record.id,
        debt_id=record.debt_id,
        cycle_id=record.cycle_id,
        amount=record.amount,
        paid_on=record.paid_on,
        source_account_id=record.source_account_id,
        installment_plan_id=record.installment_plan_id,
        kind=record.kind,
        status=record.status,
        overpayment_amount=record.overpayment_amount,
        note=record.note,
        created_at=record.created_at,
        void_reason=record.void_reason,
    )
