from app.shared.domain.exceptions import ConflictError, NotFoundError, ValidationError


class LiabilityNotFoundError(NotFoundError):
    """La deuda o un recurso suyo no existe o no pertenece al usuario."""

    def __init__(self, message: str = "Recurso no encontrado") -> None:
        super().__init__(message)


class LiabilityConflictError(ConflictError):
    """La solicitud choca con el estado financiero actual."""


class LiabilityValidationError(ValidationError):
    """La solicitud viola invariantes del dominio de deudas."""
