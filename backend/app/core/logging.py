"""Privacy-conscious request logging, without paths, bodies or query strings."""
import json
import logging
from datetime import UTC, datetime


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps({
            'timestamp': datetime.fromtimestamp(record.created, UTC).isoformat(),
            'level': record.levelname,
            'event': record.getMessage(),
            **{key: getattr(record, key) for key in ('request_id', 'status_code', 'duration_ms')
               if hasattr(record, key)},
        })


def configure_logging(level: str) -> logging.Logger:
    logger = logging.getLogger('researchmind.requests')
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.propagate = False
    return logger
