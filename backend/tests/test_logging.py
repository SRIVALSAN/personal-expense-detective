import json
import logging

from app import db
from app.config import get_settings
from app.logging_setup import setup_logging


def _flush():
    for lg in (logging.getLogger(), logging.getLogger("expense_detective.agent_events")):
        for h in lg.handlers:
            h.flush()


def test_logs_folder_and_files():
    log_dir = setup_logging()
    assert log_dir == get_settings().log_path and log_dir.is_dir()
    assert setup_logging() == log_dir  # idempotent: no duplicate handlers
    db.log_agent_run("RUN-T1", "conv-1", "How much on food?")
    db.log_tool_execution("EXP-001", "RUN-T1", "analyse_spending_by_category", {"category": "Food"}, "success", None, 12)
    db.log_tool_execution("EXP-002", "RUN-T1", "compare_periods", {}, "error", "INVALID_DATE_RANGE", 3)
    db.finish_agent_run("RUN-T1", "completed", 2, 2, 950, None)
    _flush()

    events = [json.loads(line) for line in (log_dir / "agent.jsonl").read_text(encoding="utf-8").splitlines()]
    mine = [e for e in events if e.get("run_id") == "RUN-T1"]
    assert [e["event"] for e in mine] == ["run_started", "tool_execution", "tool_execution", "run_finished"]
    assert mine[1]["arguments"] == {"category": "Food"} and "ts" in mine[0]

    app_log = (log_dir / "app.log").read_text(encoding="utf-8")
    assert "Agent run RUN-T1 started" in app_log and app_log.count("Agent run RUN-T1 started") == 1
    errors = (log_dir / "errors.log").read_text(encoding="utf-8")
    assert "INVALID_DATE_RANGE" in errors and "RUN-T1 started" not in errors
