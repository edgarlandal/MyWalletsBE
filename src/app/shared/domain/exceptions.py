"""Errores de dominio genéricos; core/exceptions.py los traduce a HTTP."""


class DomainError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    pass


class ConflictError(DomainError):
    pass


class ValidationError(DomainError):
    pass


class PermissionDeniedError(DomainError):
    pass


class UnauthenticatedError(DomainError):
    pass


class RateLimitedError(DomainError):
    pass
