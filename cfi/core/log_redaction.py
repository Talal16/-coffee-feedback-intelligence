"""Keep OAuth codes, state and begin links out of logs.

uvicorn's access log and httpx's request log print full URLs, query string included. For the
connector begin and callback paths that query string carries a one-time authorization code,
signed state or begin link, so it is replaced with "?[redacted]" before any handler sees it.
"""
import logging
import re

_SENSITIVE = re.compile(r"(/api/v1/connectors/[^/?\s]+/(?:callback|begin))\?[^\s\"']*")


def redact(text: str) -> str:
    return _SENSITIVE.sub(r"\1?[redacted]", text)


class OAuthQueryRedactor(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple) and record.args:
            record.args = tuple(redact(a) if isinstance(a, str) else
                                (redact(str(a)) if "connectors" in str(a) else a)
                                for a in record.args)
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        return True


_FILTER = OAuthQueryRedactor()
LOGGERS = ("uvicorn.access", "uvicorn.error", "httpx", "httpcore")


def install() -> None:
    for name in LOGGERS:
        logger = logging.getLogger(name)
        if _FILTER not in logger.filters:
            logger.addFilter(_FILTER)
