"""Structured job logs with IDs and stages, without video or frame contents."""
from datetime import datetime, timezone
import json
import logging


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {'time': datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
                   'level': record.levelname, 'message': record.getMessage()}
        for field in ('job_id', 'stage', 'attempt'):
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info:
            payload['exception'] = self.formatException(record.exc_info)
        return json.dumps(payload)


def job_logger():
    logger = logging.getLogger('touchline.jobs')
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.propagate = False
    logger.setLevel(logging.INFO)
    return logger
