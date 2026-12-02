"""Domain and HTTP exception definitions for FieldPulse AI."""

from typing import Any

from fastapi import HTTPException, status


class AppException(HTTPException):
    """Base structured application exception."""

    def __init__(
        self,
        status_code: int,
        error_code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.error_code = error_code
        self.message = message
        self.details = details or {}
        super().__init__(
            status_code=status_code,
            detail={
                "error_code": error_code,
                "message": message,
                "details": self.details,
            },
        )


class AuthenticationError(AppException):
    """Raised when credentials or JWT tokens are invalid."""

    def __init__(self, message: str = "Invalid credentials or expired session") -> None:
        super().__init__(status.HTTP_401_UNAUTHORIZED, "AUTHENTICATION_ERROR", message)


class AuthorizationError(AppException):
    """Raised when a technician lacks permission for an operation."""

    def __init__(self, message: str = "Insufficient permissions for this action") -> None:
        super().__init__(status.HTTP_403_FORBIDDEN, "AUTHORIZATION_ERROR", message)


class NotFoundError(AppException):
    """Raised when a requested entity does not exist."""

    def __init__(self, entity: str, identifier: str) -> None:
        super().__init__(
            status.HTTP_404_NOT_FOUND,
            "NOT_FOUND",
            f"{entity} '{identifier}' was not found",
            {"entity": entity, "identifier": identifier},
        )


class ConflictError(AppException):
    """Raised on concurrency, duplicate, or invalid state transitions."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(status.HTTP_409_CONFLICT, "CONFLICT_ERROR", message, details)


class ValidationAppError(AppException):
    """Raised on domain validation failures."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            message,
            details,
        )
