"""Domain/service-level exceptions mapped cleanly to HTTP responses."""


class ServiceError(Exception):
    """Base error for application service failures."""


class NotFoundError(ServiceError):
    """Raised when a requested entity or parent event does not exist."""


class ConflictError(ServiceError):
    """Raised on duplicate or conflicting resource state."""


class DomainValidationError(ServiceError):
    """Raised when cross-entity or business validation fails."""
