from app.shared.domain.exceptions import ConflictError, NotFoundError, ValidationError


class MonthlyPaymentNotFoundError(NotFoundError):
    """El plan, el renglón o la deuda no existe o no pertenece al usuario."""

    def __init__(self, message: str = "Recurso no encontrado") -> None:
        super().__init__(message)


class MonthlyPaymentConflictError(ConflictError):
    """La operación choca con el estado actual del plan o de las cuentas."""


class MonthlyPaymentValidationError(ValidationError):
    """La solicitud viola las reglas de los pagos mensuales."""
