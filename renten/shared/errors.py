"""Base exception for rule violations raised by domain and service code."""


class DomainError(Exception):
    """A business rule refused the operation; the interface layer maps it."""


class NotFound(DomainError):
    """The record does not exist, or the actor may not know that it does."""
