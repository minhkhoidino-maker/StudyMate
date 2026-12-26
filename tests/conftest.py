"""Shared fixtures. Tests run on a throwaway SQLite file with the offline stub AI."""

import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="studymate-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db"
os.environ["UPLOAD_DIR"] = f"{_TMP}/uploads"
os.environ["LLM_PROVIDER"] = "stub"
os.environ["APP_ENV"] = "test"
os.environ["TAVILY_API_KEY"] = ""  # no web search in tests, even when .env has a key
for _name in (
    "OPENROUTER_API_KEY",
    "OPENROUTER_MODEL",
    "CLOUDFLARE_API_TOKEN",
    "CLOUDFLARE_ACCOUNT_ID",
    "GITHUB_MODELS_TOKEN",
    "GITHUB_MODELS_MODEL",
    "HARD_LLM_PROVIDER",
    "HARD_LLM_API_KEY",
    "ANTHROPIC_API_KEY",  # v2: the team Claude key in .env must never reach a test
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "MISTRAL_API_KEY",
    "OPENAI_API_KEY",
    "SUPABASE_URL",
    "SUPABASE_SERVICE_ROLE_KEY",
    "COOKIE_DOMAIN",
    "RESEND_API_KEY",
    "BREVO_API_KEY",
    "MAIL_WEBHOOK_URL",
    "MAIL_WEBHOOK_SECRET",
    "SMTP_USER",
    "SMTP_PASSWORD",
):
    os.environ[_name] = ""  # tests never use the team's real keys (they set fakes themselves)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src.ai import llm as llm_module  # noqa: E402
from src.ai.stub import StubClient  # noqa: E402
from src.books import ocr  # noqa: E402
from src.core import jobs, ratelimit  # noqa: E402
from src.db import Base, engine, init_db  # noqa: E402
from src.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    """Every test starts with empty tables and no stub fixtures."""
    with engine.begin() as conn:
        conn.exec_driver_sql("DROP TABLE IF EXISTS chunks_fts")
    Base.metadata.drop_all(engine)
    init_db()
    StubClient.clear()
    ratelimit.reset()
    jobs.reset()
    ocr.use_engines({})  # v2 WP19: never load the OCR models in tests (fakes are injected)
    llm_module.reset_hard_budget()
    yield


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def signed_in(client: TestClient) -> TestClient:
    """A client with a freshly created, signed-in account."""
    body = {
        "name": "An",
        "email": "an@example.com",
        "password": "secret123",
        "confirm_password": "secret123",
    }
    assert client.post("/api/v1/auth/signup", json=body).status_code == 201
    return client
