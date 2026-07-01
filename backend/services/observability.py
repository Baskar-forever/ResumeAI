"""
Structured observability helpers for request-scoped logging.
"""

from __future__ import annotations

import contextvars
import json
import logging
import sys
import time
import uuid
from typing import Any


request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
llm_provider_var: contextvars.ContextVar[str] = contextvars.ContextVar("llm_provider", default="-")
llm_model_var: contextvars.ContextVar[str] = contextvars.ContextVar("llm_model", default="-")


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]


def set_request_id(request_id: str) -> contextvars.Token[str]:
    return request_id_var.set(request_id)


def reset_request_id(token: contextvars.Token[str]) -> None:
    request_id_var.reset(token)


def get_request_id() -> str:
    return request_id_var.get()


def set_llm_metadata(provider: str, model: str) -> tuple[contextvars.Token[str], contextvars.Token[str]]:
    return llm_provider_var.set(provider), llm_model_var.set(model)


def reset_llm_metadata(
    provider_token: contextvars.Token[str],
    model_token: contextvars.Token[str],
) -> None:
    llm_provider_var.reset(provider_token)
    llm_model_var.reset(model_token)


def get_llm_metadata() -> dict[str, str]:
    return {
        "provider": llm_provider_var.get(),
        "model": llm_model_var.get(),
    }


def now_ms() -> int:
    return int(time.perf_counter() * 1000)


def categorize_error(exc: Exception) -> str:
    name = exc.__class__.__name__
    if name in {"RateLimitError", "TimeoutError"}:
        return "provider_timeout_or_rate_limit"
    if name in {"HTTPException"}:
        return "http_error"
    if "playwright" in name.lower():
        return "pdf_generation_error"
    if "pdf" in name.lower():
        return "pdf_parse_error"
    if "json" in name.lower():
        return "llm_parse_error"
    return "unexpected_error"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": int(record.created * 1000),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", get_request_id()),
        }
        extra = getattr(record, "extra", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging() -> None:
    root = logging.getLogger()
    if getattr(configure_logging, "_configured", False):
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)

    for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "fastapi"):
        logging.getLogger(name).setLevel(logging.INFO)

    configure_logging._configured = True


def get_logger(name: str) -> logging.LoggerAdapter:
    return logging.LoggerAdapter(logging.getLogger(name), {"request_id": get_request_id()})


def log_event(logger: logging.LoggerAdapter, event: str, **fields: Any) -> None:
    logger.info(event, extra={"extra": fields, "request_id": get_request_id()})
