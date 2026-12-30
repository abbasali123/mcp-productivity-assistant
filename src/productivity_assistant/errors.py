class AssistantError(Exception):
    """Base class for domain errors (mapped to HTTP codes by the API)."""


class ValidationError(AssistantError):
    pass


class NotFoundError(AssistantError):
    pass


class ConflictError(AssistantError):
    pass
