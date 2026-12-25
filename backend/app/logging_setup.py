"""File logging: everything the backend does is written to rotating files in LOG_DIR (default backend/logs).

Files
- app.log     human-readable log of the server: startup, HTTP requests, uploads, agent runs, warnings, errors
- errors.log  only WARNING and above, for a quick look at what went wrong
- agent.jsonl one JSON object per line for every agent event (run start/finish, LLM call, tool execution),
              easy to grep or load into pandas

Secrets are never logged: API keys live only in settings and no handler formats request headers.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from .config import get_settings

_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_configured_dir: Path | None = None
agent_log = logging.getLogger("expense_detective.agent_events")


class _JsonLines(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = getattr(record, "event", None) or {"message": record.getMessage()}
        return json.dumps({"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), **event},
                          default=str, ensure_ascii=False)


def _rotating(path: Path, level: int, formatter: logging.Formatter, max_bytes: int, backups: int) -> RotatingFileHandler:
    h = RotatingFileHandler(path, maxBytes=max_bytes, backupCount=backups, encoding="utf-8", delay=True)
    h.setLevel(level)
    h.setFormatter(formatter)
    h._expdet = True  # type: ignore[attr-defined]  # marks our handlers so setup stays idempotent
    return h


def setup_logging() -> Path:
    """Create the log folder and attach file handlers. Safe to call more than once."""
    global _configured_dir
    s = get_settings()
    log_dir = s.log_path
    if _configured_dir == log_dir:
        return log_dir
    log_dir.mkdir(parents=True, exist_ok=True)
    level = getattr(logging, s.log_level.upper(), logging.INFO)
    max_bytes, backups = s.log_max_mb * 1024 * 1024, s.log_backup_count
    text = logging.Formatter(_FORMAT)

    app_file = _rotating(log_dir / "app.log", level, text, max_bytes, backups)
    err_file = _rotating(log_dir / "errors.log", logging.WARNING, text, max_bytes, backups)
    console = logging.StreamHandler()
    console.setLevel(level)
    console.setFormatter(text)
    console._expdet = True  # type: ignore[attr-defined]

    root = logging.getLogger()
    root.setLevel(level)
    # uvicorn's own loggers don't propagate to root, so they get the file handlers directly
    # (this is how startup failures such as "address already in use" reach app.log / errors.log).
    # HTTP requests are logged by the API's own middleware (with timings), so uvicorn.access is not duplicated here.
    targets = [(root, [app_file, err_file, console]),
               (logging.getLogger("uvicorn"), [app_file, err_file])]
    for logger, handlers in targets:
        for old in [h for h in logger.handlers if getattr(h, "_expdet", False)]:
            logger.removeHandler(old)
            old.close()
        for h in handlers:
            logger.addHandler(h)

    for old in [h for h in agent_log.handlers if getattr(h, "_expdet", False)]:
        agent_log.removeHandler(old)
        old.close()
    agent_log.addHandler(_rotating(log_dir / "agent.jsonl", logging.INFO, _JsonLines(), max_bytes, backups))
    agent_log.setLevel(logging.INFO)
    agent_log.propagate = False

    # Third-party request loggers are noisy and could echo request details; keep them to warnings.
    for name in ("httpx", "httpx2", "httpcore", "google_genai", "google.genai", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)
    # The SDK warns on every tool-call response that it skipped non-text parts; that is expected here.
    logging.getLogger("google_genai.types").setLevel(logging.ERROR)

    _configured_dir = log_dir
    logging.getLogger("expense_detective").info("Logging to %s (level %s)", log_dir, logging.getLevelName(level))
    return log_dir


def log_event(event: str, **fields: Any) -> None:
    """Write one structured agent event to agent.jsonl."""
    agent_log.info(event, extra={"event": {"event": event, **fields}})
