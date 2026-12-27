from app.shared.domain.exceptions import ConflictError, NotFoundError, ValidationError


class AccountNotFoundError(NotFoundError):
    def __init__(self, message: str = "Cuenta no encontrada") -> None:
        super().__init__(message)


class AccountArchivedError(ConflictError):
    def __init__(self, message: str) -> None:
        super().__init__(message)


class InsufficientFundsError(ConflictError):
    def __init__(self, message: str) -> None:
        super().__init__(message)


class InvalidYieldPeriodError(ValidationError):
    def __init__(self) -> None:
        super().__init__("El periodo debe estar entre 1 y 366 días")
