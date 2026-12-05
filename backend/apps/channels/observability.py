import json
import logging

from django.utils import timezone


def log_structured(logger: logging.Logger, level: int, event: str, **fields) -> None:
    """Emite un registro estructurado en formato JSON para observabilidad del pipeline."""
    payload = {
        "event": event,
        "timestamp": timezone.now().isoformat(),
        **fields,
    }
    logger.log(level, json.dumps(payload, ensure_ascii=False, default=str))
