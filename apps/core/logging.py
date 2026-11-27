"""Logging helpers: request IDs, redaction of personal data, and a database handler."""
import logging
import re
import threading
import traceback

_local = threading.local()

_REDACTIONS = [
    # API keys and tokens in JSON bodies, query strings and headers
    (re.compile(r'("?(?:apiKey|api[_-]?key|access_token|refresh_token|client_secret|password)"?\s*[:=]\s*"?)([^"&\s,}]+)', re.I), r"\1[REDACTED]"),
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.I), r"\1[REDACTED]"),
    (re.compile(r"(ApiKey:)\S+", re.I), r"\1[REDACTED]"),
    # Bangladeshi mobile numbers: keep the last 3 digits
    (re.compile(r"(?<!\d)(?:\+?880|0)?(1[3-9]\d{5})(\d{3})(?!\d)"), r"01XXXXXX\2"),
    # Email addresses: keep the first letter and the domain
    (re.compile(r"\b([A-Za-z0-9])[A-Za-z0-9._%+\-]*@([A-Za-z0-9.\-]+\.[A-Za-z]{2,})\b"), r"\1***@\2"),
]


def redact(text: str) -> str:
    if not text:
        return text
    for pattern, repl in _REDACTIONS:
        text = pattern.sub(repl, text)
    return text


def set_request_context(request_id: str = "", user_id=None, path: str = ""):
    _local.request_id = request_id
    _local.user_id = user_id
    _local.path = path


def get_request_context():
    return (
        getattr(_local, "request_id", ""),
        getattr(_local, "user_id", None),
        getattr(_local, "path", ""),
    )


class RequestIdFilter(logging.Filter):
    def filter(self, record):
        record.request_id = get_request_context()[0] or "-"
        return True


class RedactFilter(logging.Filter):
    def filter(self, record):
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001
            return True
        record.msg = redact(message)
        record.args = None
        return True


class DatabaseLogHandler(logging.Handler):
    """Writes records to TechLog for the super admin log viewer."""

    def emit(self, record):
        if getattr(_local, "in_emit", False):
            return
        _local.in_emit = True
        try:
            from apps.core.models import TechLog

            request_id, user_id, path = get_request_context()
            exc_text = ""
            if record.exc_info:
                exc_text = redact("".join(traceback.format_exception(*record.exc_info)))
            context = getattr(record, "context", None)
            TechLog.objects.create(
                level=record.levelname,
                logger=record.name[:80],
                message=redact(record.getMessage())[:5000],
                path=(path or "")[:300],
                user_id=user_id,
                request_id=(request_id or "")[:16],
                context=context if isinstance(context, dict) else {},
                exc_text=exc_text[:20000],
            )
        except Exception:  # noqa: BLE001 - logging must never break the request
            pass
        finally:
            _local.in_emit = False


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"addakhana.{name}")
