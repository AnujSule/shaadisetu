"""Domain/service-level exceptions mapped cleanly to HTTP responses."""


class ServiceError(Exception):
    """Base error for application service failures."""


class NotFoundError(ServiceError):
    """Raised when a requested entity or parent event does not exist."""


class UnauthorizedError(ServiceError):
    """Raised when authentication is required or credentials/session are invalid."""


class ForbiddenError(ServiceError):
    """Raised when an authenticated user lacks permission for an action."""


class ConflictError(ServiceError):
    """Raised on duplicate or conflicting resource state."""


class ConcurrencyConflictError(ConflictError):
    """Raised when an optimistic-locking version/revision check or write lock fails."""


class DomainValidationError(ServiceError):
    """Raised when cross-entity or business validation fails."""
