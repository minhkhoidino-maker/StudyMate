"""FastAPI application. Run: uvicorn src.main:app --reload"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.ai.mode import AiModeMiddleware
from src.auth.ai_usage import AiUsageMiddleware
from src.auth.router import router as auth_router
from src.books.assets_router import router as assets_router
from src.books.live_router import router as live_router
from src.books.router import router as books_router
from src.butler.router import router as butler_router
from src.chat.router import router as chat_router
from src.core.config import get_settings
from src.core.errors import install_error_handlers
from src.core.http_security import CsrfMiddleware, SecurityHeadersMiddleware
from src.courses.router import router as courses_router
from src.db import init_db
from src.exams.router import router as exams_router
from src.lecture.router import router as lecture_router
from src.library.router import router as library_router
from src.notifications.router import router as notifications_router
from src.planner.router import router as planner_router
from src.practice.quiz_router import router as quiz_router
from src.progress.router import router as progress_router

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="StudyMate API", version="0.1.0", lifespan=lifespan)
install_error_handlers(app)
app.add_middleware(AiUsageMiddleware)  # SET-05: AI use outside chat
app.add_middleware(AiModeMiddleware)  # v2, D10: the No-AI switch, per request
app.add_middleware(CsrfMiddleware)  # R7: unsafe requests must come from FRONTEND_ORIGIN
app.add_middleware(
    CORSMiddleware,
    allow_origins=[get_settings().FRONTEND_ORIGIN],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Accept", "Accept-Language"],
)
app.add_middleware(SecurityHeadersMiddleware)  # R7: outermost, so every answer carries them

for router in (
    auth_router,
    courses_router,
    books_router,
    assets_router,
    lecture_router,
    quiz_router,
    butler_router,
    live_router,
    planner_router,
    library_router,
    exams_router,
    chat_router,
    notifications_router,
    progress_router,
):
    app.include_router(router, prefix=API_PREFIX)


@app.get(f"{API_PREFIX}/health")
def health() -> dict:
    """Liveness check used by the frontend and the demo checklist."""
    return {"status": "ok", "llm_provider": get_settings().LLM_PROVIDER}
