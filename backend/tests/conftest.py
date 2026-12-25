import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp(prefix="expdet_")
os.environ["DATABASE_PATH"] = str(Path(_tmp) / "test.db")
os.environ["GEMINI_API_KEY"] = ""
os.environ["LOG_DIR"] = str(Path(_tmp) / "logs")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db  # noqa: E402
from app.data_store import clear_all_transactions  # noqa: E402
from app.ingestion import build_preview, commit_preview  # noqa: E402

SAMPLE = Path(__file__).resolve().parent.parent.parent / "sample_data"


@pytest.fixture(autouse=True)
def fresh_db():
    db.init_db()
    clear_all_transactions()
    yield


@pytest.fixture
def loaded():
    content = (SAMPLE / "sample_transactions.csv").read_bytes()
    preview = build_preview([("sample_transactions.csv", content)], None)
    return commit_preview(preview.preview_token)
