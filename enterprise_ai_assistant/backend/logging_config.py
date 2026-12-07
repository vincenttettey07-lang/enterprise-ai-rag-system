import json
import logging

from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

LOG_DIR = PROJECT_ROOT / "data" / "logs"

class JSONFormatter(logging.Formatter):
    """
    Format application logs as JSON lines.
    """

    def format(self, record):

        log_entry = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                tz=timezone.utc
            ).isoformat(),

            "level": record.levelname,

            "logger": record.name,

            "message": record.getMessage()
        }

        # Include only approved operational metadata.
        safe_fields = [
            "request_id",
            "method",
            "route",
            "status_code",
            "duration_ms",
            "user_id",
            "operation",
            "error_type"
        ]

        for field in safe_fields:

            value = getattr(
                record,
                field,
                None
            )

            if value is not None:
                log_entry[field] = value

        if record.exc_info:

            log_entry["exception"] = (
                self.formatException(record.exc_info)
            )

        return json.dumps(
            log_entry,
            ensure_ascii=False
        )

def configure_logging():

    LOG_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    root_logger = logging.getLogger()

    # Avoid adding duplicate handlers during reloads.
    if getattr(
        root_logger,
        "_enterprise_logging_configured",
        False
    ):
        return

    root_logger.setLevel(logging.INFO)

    formatter = JSONFormatter()

    # Console output
    console_handler = logging.StreamHandler()

    console_handler.setFormatter(formatter)

    # Rotating log file
    file_handler = RotatingFileHandler(
        LOG_DIR / "assistant.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8"
    )

    file_handler.setFormatter(formatter)

    root_logger.addHandler(console_handler)

    root_logger.addHandler(file_handler)

    root_logger._enterprise_logging_configured = True