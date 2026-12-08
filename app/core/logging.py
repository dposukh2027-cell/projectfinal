import json
import logging
import os
import re
from logging.handlers import RotatingFileHandler
from typing import Any

from app.core.request_context import request_id_var

ALLOWED_FIELDS = {
    "timestamp",
    "level",
    "logger",
    "message",
    "request_id",
    "event",
    "status_code",
    "status",
    "provider",
    "provider_kind",
    "model",
    "prompt_version",
    "duration_ms",
    "cache_hit",
    "error_type",
}
SECRET_PATTERN = re.compile(r"(?i)(bearer\s+|api[_-]?key[=:]\s*|password[=:]\s*)[^\s,;]+")
STRING_FIELDS = {
    "request_id",
    "event",
    "status",
    "provider",
    "provider_kind",
    "model",
    "prompt_version",
    "error_type",
}


class JsonSafeFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "message": SECRET_PATTERN.sub(r"\1[REDACTED]", record.getMessage())[:500],
        }
        for field in ALLOWED_FIELDS - {"timestamp", "level", "logger", "message"}:
            value = getattr(record, field, None)
            if field == "request_id" and value is None:
                value = request_id_var.get()
            if field in STRING_FIELDS and value is not None:
                payload[field] = str(value)[:100]
            elif field == "duration_ms" and isinstance(value, (int, float)):
                payload[field] = round(value, 2)
            elif field == "status_code" and isinstance(value, int):
                payload[field] = value
            elif field == "cache_hit" and isinstance(value, bool):
                payload[field] = value
        return json.dumps({key: value for key, value in payload.items() if key in ALLOWED_FIELDS})


def configure_logging(path: str, max_bytes: int, backups: int) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    handler = RotatingFileHandler(path, maxBytes=max_bytes, backupCount=backups, encoding="utf-8")
    handler.setFormatter(JsonSafeFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
