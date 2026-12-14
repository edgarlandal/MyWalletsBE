class LiabilityError(Exception):
    """Base error for liability business rules."""


class LiabilityNotFound(LiabilityError):
    """A debt or debt-owned resource does not belong to the current user."""


class LiabilityConflict(LiabilityError):
    """A request conflicts with the current financial state."""


class LiabilityValidationError(LiabilityError):
    """A request violates liability domain invariants."""
