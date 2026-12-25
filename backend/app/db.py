"""SQLite persistence: transactions, upload metadata, conversations and execution logs."""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import get_settings

_lock = threading.RLock()

from .logging_setup import log_event

_log = logging.getLogger("expense_detective.agent")

SCHEMA = """
CREATE TABLE IF NOT EXISTS uploads (
    upload_id TEXT PRIMARY KEY,
    filenames TEXT NOT NULL,
    rows_received INTEGER NOT NULL,
    rows_inserted INTEGER NOT NULL,
    duplicates_skipped INTEGER NOT NULL,
    invalid_rows INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    row_key TEXT PRIMARY KEY,           -- dedupe fingerprint
    transaction_id TEXT NOT NULL,
    date TEXT NOT NULL,                 -- ISO YYYY-MM-DD
    description TEXT NOT NULL,
    amount REAL NOT NULL,               -- always positive, 2dp
    type TEXT NOT NULL,                 -- DEBIT | CREDIT
    category TEXT NOT NULL,
    category_inferred INTEGER NOT NULL DEFAULT 0,
    account TEXT NOT NULL,
    merchant TEXT NOT NULL,
    balance REAL,
    flow_class TEXT NOT NULL,           -- income|refund|transfer_in|other_credit|expense|transfer_out
    source_file TEXT,
    upload_id TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_tx_date ON transactions(date);

CREATE TABLE IF NOT EXISTS conversations (
    conversation_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    role TEXT NOT NULL,                 -- user | assistant
    content TEXT NOT NULL,              -- user text, or JSON of the structured final response
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_msg_conv ON messages(conversation_id);

-- Full LLM interaction per run (question, model turns with tool calls, tool results, final answer),
-- resent to the model on follow-up questions.
CREATE TABLE IF NOT EXISTS transcript (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_transcript_conv ON transcript(conversation_id);

CREATE TABLE IF NOT EXISTS agent_runs (
    run_id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    question TEXT NOT NULL,
    outcome TEXT,
    iterations INTEGER,
    tool_calls INTEGER,
    duration_ms INTEGER,
    error TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    iteration INTEGER NOT NULL,
    model TEXT,
    decision TEXT NOT NULL,             -- AgentDecision enum value
    finish_reason TEXT,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    duration_ms INTEGER,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tool_executions (
    execution_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    arguments TEXT NOT NULL,
    status TEXT NOT NULL,
    error_code TEXT,
    duration_ms INTEGER,
    created_at TEXT NOT NULL
);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    path = get_settings().db_file
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    with _lock:
        conn = _connect()
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def log_agent_run(run_id: str, conversation_id: str, question: str) -> None:
    log_event("run_started", run_id=run_id, conversation_id=conversation_id, question=question)
    _log.info("Agent run %s started: %s", run_id, question[:200])
    with get_conn() as c:
        c.execute(
            "INSERT INTO agent_runs(run_id, conversation_id, question, created_at) VALUES (?,?,?,?)",
            (run_id, conversation_id, question, utcnow()),
        )


def finish_agent_run(run_id: str, outcome: str, iterations: int, tool_calls: int, duration_ms: int, error: str | None) -> None:
    log_event("run_finished", run_id=run_id, outcome=outcome, iterations=iterations, tool_calls=tool_calls,
              duration_ms=duration_ms, error=error)
    (_log.warning if error else _log.info)(
        "Agent run %s finished: %s, %d LLM calls, %d tool calls, %d ms%s", run_id, outcome, iterations, tool_calls,
        duration_ms, f", error: {error}" if error else "")
    with get_conn() as c:
        c.execute(
            "UPDATE agent_runs SET outcome=?, iterations=?, tool_calls=?, duration_ms=?, error=? WHERE run_id=?",
            (outcome, iterations, tool_calls, duration_ms, error, run_id),
        )


def log_llm_call(run_id: str, iteration: int, model: str, decision: str, finish_reason: str | None,
                 prompt_tokens: int | None, completion_tokens: int | None, duration_ms: int) -> None:
    log_event("llm_call", run_id=run_id, iteration=iteration, model=model, decision=decision,
              finish_reason=finish_reason, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
              duration_ms=duration_ms)
    _log.info("  LLM call %d (%s): %s, %d ms", iteration, model, decision, duration_ms)
    with get_conn() as c:
        c.execute(
            "INSERT INTO llm_calls(run_id, iteration, model, decision, finish_reason, prompt_tokens, completion_tokens,"
            " duration_ms, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, iteration, model, decision, finish_reason, prompt_tokens, completion_tokens, duration_ms, utcnow()),
        )


def log_tool_execution(execution_id: str, run_id: str, tool_name: str, arguments: Any, status: str,
                       error_code: str | None, duration_ms: int) -> None:
    log_event("tool_execution", run_id=run_id, execution_id=execution_id, tool_name=tool_name,
              arguments=arguments, status=status, error_code=error_code, duration_ms=duration_ms)
    (_log.warning if status != "success" else _log.info)(
        "  Tool %s %s: %s%s, %d ms", execution_id, tool_name, status, f" ({error_code})" if error_code else "", duration_ms)
    with get_conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO tool_executions(execution_id, run_id, tool_name, arguments, status, error_code,"
            " duration_ms, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (execution_id, run_id, tool_name, json.dumps(arguments, default=str), status, error_code, duration_ms, utcnow()),
        )
