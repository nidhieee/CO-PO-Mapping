"""Service-layer exceptions.

Services raise these; they never depend on FastAPI/HTTP. `main.py`
registers exception handlers that translate each type into the
appropriate HTTP status code and a consistent `{"error": {...}}` body,
without ever leaking a stack trace or a raw database/AI error message to
the client.
"""


class ServiceError(Exception):
    """Base class for all service-layer errors."""

    def __init__(self, message: str, *, details=None):
        super().__init__(message)
        self.message = message
        # Optional structured detail for the client (e.g. the validation
        # errors that block a verify), sent as error.details
        self.details = details


class NotFoundError(ServiceError):
    """The requested resource does not exist."""


class ConflictError(ServiceError):
    """The operation would violate a database constraint (e.g. a unique
    constraint, or a RESTRICT foreign key blocking a delete because
    dependent rows still exist)."""


class InvalidInputError(ServiceError):
    """The request is well-formed but refers to something it may not use,
    e.g. tagging a question with a CO that is not in the class's course
    policy, or an optional group whose "choose k" rule is impossible."""


class OwnershipMismatchError(ServiceError):
    """The request combines resources that don't belong to the same
    Class/Assessment/Course Policy — e.g. uploading marks against a
    Question from a different Assessment."""


class UnsupportedFileTypeError(ServiceError):
    """The uploaded file's extension/content type isn't supported for
    this operation."""


class ParsingFailureError(ServiceError):
    """The uploaded file could not be parsed into the expected structure
    (e.g. no question columns detected in a marks workbook)."""


class AIExtractionError(ServiceError):
    """The AI extraction/parsing step itself failed (e.g. the LLM
    backend is unreachable or returned an unusable response)."""


class LLMUnavailableError(ServiceError):
    """The local LLM (Ollama) is not running, or does not have the model
    extraction needs. Nothing was extracted or saved; the user can start
    Ollama and retry."""


class AuthProviderError(ServiceError):
    """The sign-in service (Supabase Auth Admin API) is not configured,
    could not be reached, or refused a request the admin panel made."""


class PasswordChangeRequiredError(ServiceError):
    """The user still has the temporary password an admin gave them: every
    route but GET /me and POST /me/password-changed is closed (403) until
    they have set their own."""


DATABASE_UNAVAILABLE_MESSAGE = "Database unavailable, please try again"


class DatabaseUnavailableError(ServiceError):
    """The database could not be reached or dropped the connection. Not
    the document's fault; the user can simply try again."""


class ConfigurationError(ServiceError):
    """A setting the feature needs is missing from the root .env (e.g.
    TEMPLATE_SIGNING_KEY). An operator has to fix it; nothing was changed."""


class CalculationFailureError(ServiceError):
    """Attainment could not be computed from the available persisted
    data (e.g. no questions matched any marks columns)."""


class ReportGenerationError(ServiceError):
    """A generated report's workbook could not be written to disk (e.g.
    disk full, permission denied)."""


class PayloadTooLargeError(ServiceError):
    """An uploaded file exceeds the maximum accepted size."""


class RateLimitExceededError(ServiceError):
    """The user has exceeded an upload rate limit or active extractions limit."""

