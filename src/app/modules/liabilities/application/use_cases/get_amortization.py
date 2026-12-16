from app.modules.liabilities.application.dtos import AmortizationOutput
from app.modules.liabilities.domain.amortization import calculate_amortization, monthly_rate
from app.modules.liabilities.domain.entities import DebtData

SUPPORTED_RATE_UNITS = {"annual", "monthly"}
SUPPORTED_RATE_TYPES = {"nominal", "effective"}


class GetAmortizationUseCase:
    """Proyecta la tabla de amortización del saldo actual de un préstamo."""

    def execute(self, debt: DebtData) -> AmortizationOutput:
        missing = self._missing_inputs(debt)
        if missing:
            return AmortizationOutput([], missing, [])
        # _missing_inputs garantiza estos campos; los asserts solo estrechan tipos para mypy.
        assert debt.ordinary_rate is not None and debt.term_months is not None  # noqa: S101
        assert debt.next_due_date is not None and debt.amortization_method is not None  # noqa: S101
        assert debt.ordinary_rate_unit is not None and debt.ordinary_rate_type is not None  # noqa: S101
        remaining_months = debt.term_months - debt.payments_made
        if remaining_months <= 0:
            return AmortizationOutput([], [], ["El plazo capturado ya fue cubierto."])
        rate = monthly_rate(debt.ordinary_rate, debt.ordinary_rate_unit, debt.ordinary_rate_type)
        schedule, remaining = calculate_amortization(
            debt.current_balance,
            rate,
            remaining_months,
            debt.next_due_date,
            debt.amortization_method,
        )
        assumption = (
            f"Tasa mensual constante; método {debt.amortization_method}; "
            "redondeo HALF_UP a centavos."
        )
        return AmortizationOutput(schedule, remaining, [assumption])

    @staticmethod
    def _missing_inputs(debt: DebtData) -> list[str]:
        missing = []
        if debt.ordinary_rate_unit not in SUPPORTED_RATE_UNITS:
            missing.append("ordinary_rate_unit (annual o monthly; daily requiere base de días)")
        if debt.ordinary_rate_type not in SUPPORTED_RATE_TYPES:
            missing.append("ordinary_rate_type")
        if debt.ordinary_rate is None:
            missing.append("ordinary_rate")
        if debt.term_months is None:
            missing.append("term_months")
        if debt.amortization_method is None:
            missing.append("amortization_method")
        if debt.next_due_date is None:
            missing.append("next_due_date")
        return missing
