from __future__ import annotations


class OneHeartError(Exception):
    exit_code = 1
    code = "ONEHEART_ERROR"

    def __init__(self, message: str, context: dict | None = None, hint: str = ""):
        super().__init__(message)
        self.message = message
        self.context = context or {}
        self.hint = hint


class ProjectNotFound(OneHeartError):
    exit_code = 2
    code = "NO_PROJECT"


class InvalidProject(OneHeartError):
    exit_code = 2
    code = "INVALID_PROJECT"


class EnvironmentError(OneHeartError):
    exit_code = 2
    code = "ENVIRONMENT_INVALID"


class UserError(OneHeartError):
    exit_code = 1
    code = "INVALID_INPUT"


class NotFound(OneHeartError):
    exit_code = 3
    code = "NOT_FOUND"


class ValidationError(OneHeartError):
    exit_code = 4
    code = "VALIDATION_FAILED"


class GenerationError(OneHeartError):
    exit_code = 5
    code = "CODEGEN_FAILED"


class RunError(OneHeartError):
    exit_code = 6
    code = "RUN_RECORD_FAILED"
