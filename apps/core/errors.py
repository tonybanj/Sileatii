"""Database context errors (LTxxx SQLSTATEs raised by ctx.* and audit.*)."""

from __future__ import annotations

CONTEXT_CODES = {
    "LT001": "no tenant context",
    "LT002": "tenant context signature invalid",
    "LT003": "access denied",
    "LT004": "credential invalid or expired",
    "LT005": "multi-factor authentication required",
    "LT006": "tenant not active",
    "LT007": "system context not allowed",
    "LT020": "audit log is append-only",
}

# How each code should surface over HTTP. LT003 and an unknown tenant look the
# same to the caller (no existence oracle).
HTTP_STATUS = {"LT001": 403, "LT002": 403, "LT003": 403, "LT004": 401, "LT005": 401, "LT006": 403, "LT007": 403}


class ContextError(Exception):
    def __init__(self, code: str, message: str | None = None):
        self.code = code
        super().__init__(message or CONTEXT_CODES.get(code, code))

    @property
    def http_status(self) -> int:
        return HTTP_STATUS.get(self.code, 403)


def sqlstate_of(exc: BaseException) -> str | None:
    cause = exc.__cause__ or exc
    return getattr(cause, "sqlstate", None) or getattr(getattr(cause, "diag", None), "sqlstate", None)


def translate(exc: BaseException) -> ContextError | None:
    code = sqlstate_of(exc)
    if code in CONTEXT_CODES:
        return ContextError(code)
    return None
