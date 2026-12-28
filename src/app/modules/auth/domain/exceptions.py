from app.shared.domain.exceptions import (
    ConflictError,
    RateLimitedError,
    UnauthenticatedError,
    ValidationError,
)


class EmailAlreadyRegisteredError(ConflictError):
    def __init__(self) -> None:
        super().__init__("El correo ya está registrado")


class InvalidCredentialsError(UnauthenticatedError):
    def __init__(self) -> None:
        super().__init__("Credenciales inválidas")


class TooManyLoginAttemptsError(RateLimitedError):
    def __init__(self) -> None:
        super().__init__("Demasiados intentos fallidos; espera 15 minutos")


class InvalidTokenError(UnauthenticatedError):
    def __init__(self) -> None:
        super().__init__("Token inválido o expirado")


class UserUnavailableError(UnauthenticatedError):
    def __init__(self) -> None:
        super().__init__("Usuario no disponible")


class IncorrectCurrentPasswordError(ValidationError):
    """422 y no 401: el token es válido y el frontend cierra la sesión al recibir 401."""

    def __init__(self) -> None:
        super().__init__("La contraseña actual no es correcta")


class PasswordUnchangedError(ValidationError):
    def __init__(self) -> None:
        super().__init__("La nueva contraseña debe ser distinta de la actual")
