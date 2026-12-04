import logging
import json
import contextvars
import os
import sys
from datetime import datetime, timezone

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class JsonFormatter(logging.Formatter):
    def format(self, record):
        base = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "event": record.getMessage(),
        }
        for k, v in record.__dict__.items():
            if k in (
                "msg", "args", "levelname", "name", "created", "msecs",
                "relativeCreated", "thread", "threadName", "processName",
                "process", "module", "filename", "funcName", "lineno",
                "exc_info", "exc_text", "stack_info", "message",
            ):
                continue
            base[k] = v
        return json.dumps(base, ensure_ascii=False)


def setup_logging(path="logs/app.jsonl"):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("app")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        logger.addHandler(handler)
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(JsonFormatter())
        logger.addHandler(sh)
    return logger


log = logging.getLogger("app")