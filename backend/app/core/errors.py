"""业务异常与统一错误响应。

服务层抛 AppError 子类，main.py 注册的异常处理器统一转成
{"error": {"code": ..., "message": ...}} JSON。
"""

from typing import Any


class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details


class DomainNotAllowed(AppError):
    status_code = 422
    code = "domain_not_allowed"


class RateLimited(AppError):
    status_code = 429
    code = "rate_limited"


class InvalidCode(AppError):
    status_code = 400
    code = "invalid_code"


class MailNotConfigured(AppError):
    status_code = 503
    code = "mail_not_configured"


class Unauthorized(AppError):
    status_code = 401
    code = "unauthorized"


class PermissionDenied(AppError):
    status_code = 403
    code = "permission_denied"


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class Conflict(AppError):
    status_code = 409
    code = "conflict"
