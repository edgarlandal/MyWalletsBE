"""Único punto de acceso a auth para otros módulos."""

from app.modules.auth.application.dtos import UserOutput as AuthenticatedUser
from app.modules.auth.presentation.dependencies import CurrentUserDep, current_user

__all__ = ["AuthenticatedUser", "CurrentUserDep", "current_user"]
