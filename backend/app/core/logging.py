import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

_PHONE_RE = re.compile(r"(\+?\d{2,3})?\d{6}(\d{4})")
_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9\-_\.]+", re.IGNORECASE)
_QUERY_SECRET_RE = re.compile(
    r"([?&](?:digits|token|pin|otp|secret|api_key|api_token)=)[^&\s\"]+",
    re.IGNORECASE,
)
_SECRET_KV_RE = re.compile(
    r'("(?:otp|pin|password|secret|token|pin_hash|password_hash|api_key|api_token)"\s*:\s*")[^"]*(")',
    re.IGNORECASE,
)


def mask_sensitive_text(text: str) -> str:
    """Mask phone numbers, query secrets, Bearer tokens, OTPs, PINs, and secrets in logs."""
    masked = _BEARER_RE.sub("Bearer [REDACTED]", text)
    masked = _QUERY_SECRET_RE.sub(r"\1[REDACTED]", masked)
    masked = _SECRET_KV_RE.sub(r"\1[REDACTED]\2", masked)
    masked = _PHONE_RE.sub(lambda m: f"{m.group(1) or ''}******{m.group(2)}", masked)
    return masked


class JsonFormatter(logging.Formatter):
    """Structured JSON log formatter with sensitive-data masking."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": mask_sensitive_text(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = mask_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with structured JSON output."""
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root_logger.handlers.clear()
    root_logger.addHandler(handler)
