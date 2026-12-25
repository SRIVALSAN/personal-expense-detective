"""FastAPI application: upload, dashboard, chat agent and logs."""
from __future__ import annotations

import json
import logging
import time
from typing import Annotated

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse

from . import db
from .agent import AgentEngine, LLMProviderError, get_provider
from .config import get_settings
from .dashboard import DashboardResponse, build_dashboard
from .data_store import clear_all_transactions, load_transactions
from .logging_setup import setup_logging
from .ingestion import SAMPLE_TEMPLATE, IngestionError, build_preview, commit_preview
from .schemas import ChatRequest, ChatResponse, CommitRequest, CommitResult, PreviewResponse
from .tools import REGISTRY

settings = get_settings()
setup_logging()
log = logging.getLogger("expense_detective.api")
app = FastAPI(title="Personal Expense Detective API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def _log_requests(request: Request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("%s %s failed", request.method, request.url.path)
        raise
    ms = (time.perf_counter() - start) * 1000
    (log.warning if response.status_code >= 400 else log.info)(
        "%s %s -> %d (%.0f ms)", request.method, request.url.path, response.status_code, ms)
    return response


@app.on_event("startup")
def _startup() -> None:
    db.init_db()
    log.info("Backend started: provider=%s model=%s key_configured=%s database=%s logs=%s", settings.llm_provider,
             settings.llm_model, settings.llm_configured, settings.db_file, settings.log_path)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "llm_provider": settings.llm_provider, "llm_configured": settings.llm_configured,
            "llm_key_env": settings.llm_key_env, "model": settings.llm_model, "currency": settings.currency, "transaction_count": len(load_transactions()),
            "limits": {"max_iterations": settings.agent_max_iterations, "max_tool_calls": settings.agent_max_tool_calls,
                       "tool_timeout_s": settings.agent_tool_timeout_seconds}}


# ------------------------------------------------------------------ upload

@app.get("/api/upload/template", response_class=FileResponse)
def template() -> FileResponse:
    if not SAMPLE_TEMPLATE.exists():
        raise HTTPException(404, "Template not found")
    return FileResponse(SAMPLE_TEMPLATE, media_type="text/csv", filename="expense_detective_template.csv")


@app.post("/api/upload/preview", response_model=PreviewResponse)
async def upload_preview(files: Annotated[list[UploadFile], File()], column_mapping: Annotated[str | None, Form()] = None) -> PreviewResponse:
    try:
        mapping = json.loads(column_mapping) if column_mapping else None
        if mapping is not None and not isinstance(mapping, dict):
            raise IngestionError("column_mapping must be a JSON object")
        payload = [(f.filename or "upload.csv", await f.read()) for f in files]
        return build_preview(payload, mapping)
    except (IngestionError, json.JSONDecodeError) as exc:
        log.warning("Upload preview rejected: %s", exc)
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/upload/commit", response_model=CommitResult)
def upload_commit(req: CommitRequest) -> CommitResult:
    try:
        result = commit_preview(req.preview_token)
        log.info("Upload committed: %s", result.model_dump_json(exclude_none=True)[:500])
        return result
    except IngestionError as exc:
        log.warning("Upload commit rejected: %s", exc)
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/uploads")
def uploads() -> list[dict]:
    with db.get_conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM uploads ORDER BY created_at DESC LIMIT 50")]


@app.delete("/api/transactions")
def delete_transactions() -> dict:
    return {"deleted": clear_all_transactions()}


@app.get("/api/transactions")
def transactions(limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0)) -> dict:
    df = load_transactions().sort_values("date", ascending=False)
    page = df.iloc[offset: offset + limit].copy()
    page["date"] = page["date"].dt.strftime("%Y-%m-%d")
    cols = ["transaction_id", "date", "description", "merchant", "category", "account", "amount", "type", "flow_class", "balance"]
    return {"total": len(df), "rows": json.loads(page[cols].to_json(orient="records"))}


# ------------------------------------------------------------------ dashboard

@app.get("/api/dashboard", response_model=DashboardResponse)
def dashboard(start_date: str | None = None, end_date: str | None = None, category: Annotated[list[str] | None, Query()] = None,
              account: Annotated[list[str] | None, Query()] = None, merchant: Annotated[list[str] | None, Query()] = None,
              type: str | None = None) -> DashboardResponse:  # noqa: A002
    return build_dashboard(settings.currency, start_date, end_date, category, account, merchant, type)


# ------------------------------------------------------------------ agent

@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    try:
        provider = get_provider(settings)
    except LLMProviderError as exc:
        log.error("LLM provider unavailable: %s", exc)
        raise HTTPException(503, str(exc)) from exc
    return AgentEngine(settings, provider).run(req.message.strip(), req.conversation_id)


@app.get("/api/tools")
def tools() -> list[dict]:
    """The exact tool definitions (strict JSON Schemas) sent to the LLM."""
    return [spec.definition() for spec in REGISTRY.values()]


@app.get("/api/logs/runs")
def runs(limit: int = Query(20, ge=1, le=200)) -> list[dict]:
    with db.get_conn() as c:
        out = [dict(r) for r in c.execute("SELECT * FROM agent_runs ORDER BY created_at DESC LIMIT ?", (limit,))]
        for r in out:
            r["tool_executions"] = [dict(t) for t in c.execute(
                "SELECT execution_id, tool_name, arguments, status, error_code, duration_ms FROM tool_executions WHERE run_id=? ORDER BY created_at",
                (r["run_id"],))]
            r["llm_calls"] = [dict(t) for t in c.execute(
                "SELECT iteration, decision, finish_reason, prompt_tokens, completion_tokens, duration_ms FROM llm_calls WHERE run_id=? ORDER BY id",
                (r["run_id"],))]
    return out


@app.get("/", response_class=PlainTextResponse)
def root() -> str:
    return "Personal Expense Detective API — see /docs"
