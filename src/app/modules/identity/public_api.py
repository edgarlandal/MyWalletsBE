"""Único punto de acceso a identity para otros módulos."""

from app.modules.identity.application.dtos import UserOutput as AuthenticatedUser
from app.modules.identity.presentation.dependencies import CurrentUserDep, current_user

__all__ = ["AuthenticatedUser", "CurrentUserDep", "current_user"]
