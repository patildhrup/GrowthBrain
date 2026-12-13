from __future__ import annotations


class GrowthBrainError(Exception):
    """Base error for the application."""

    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, *, details: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationError(GrowthBrainError):
    status_code = 422
    code = "validation_error"


class NotFoundError(GrowthBrainError):
    status_code = 404
    code = "not_found"


class PermissionDeniedError(GrowthBrainError):
    status_code = 403
    code = "permission_denied"


class ApprovalError(GrowthBrainError):
    status_code = 409
    code = "approval_error"


class LLMError(GrowthBrainError):
    status_code = 502
    code = "llm_error"


class LLMNotConfiguredError(GrowthBrainError):
    status_code = 503
    code = "llm_not_configured"


class ToolExecutionError(GrowthBrainError):
    status_code = 502
    code = "tool_execution_error"


class WorkflowConflictError(GrowthBrainError):
    status_code = 409
    code = "workflow_conflict"
