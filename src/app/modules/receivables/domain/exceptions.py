from app.shared.domain.exceptions import NotFoundError, ValidationError


class ReceivableNotFoundError(NotFoundError):
    """El registro no existe o no pertenece al usuario."""

    def __init__(self) -> None:
        super().__init__("Registro no encontrado")


class ReceivableValidationError(ValidationError):
    """El abono viola las reglas de Me deben."""
