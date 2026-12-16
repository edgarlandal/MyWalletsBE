from app.shared.domain.exceptions import ConflictError, UnauthenticatedError


class EmailAlreadyRegisteredError(ConflictError):
    def __init__(self) -> None:
        super().__init__("El correo ya está registrado")


class InvalidCredentialsError(UnauthenticatedError):
    def __init__(self) -> None:
        super().__init__("Credenciales inválidas")


class InvalidTokenError(UnauthenticatedError):
    def __init__(self) -> None:
        super().__init__("Token inválido o expirado")


class UserUnavailableError(UnauthenticatedError):
    def __init__(self) -> None:
        super().__init__("Usuario no disponible")
