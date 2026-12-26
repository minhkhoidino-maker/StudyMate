"""App settings, read once from environment variables / the .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_ENV: str = "dev"  # dev | test | prod
    APP_TIMEZONE: str = "Asia/Ho_Chi_Minh"
    DATABASE_URL: str = "sqlite:///data/studymate.db"
    UPLOAD_DIR: Path = Path("data/uploads")
    # Optional Supabase Storage backup for ephemeral hosts (e.g. Render Free); empty = local only
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "uploads"
    FRONTEND_ORIGIN: str = "http://localhost:5173"  # comma-separated origins allowed in prod
    SECRET_KEY: str = "change-me-in-.env"

    # Auth (ACC-02, ACC-04)
    SESSION_IDLE_HOURS: int = 2
    SESSION_MAX_HOURS: int = 12  # R7: absolute life of a session without "remember me"
    COOKIE_SAMESITE: str = "lax"  # lax | strict | none (none = API on another site; needs HTTPS)
    COOKIE_DOMAIN: str = ""  # e.g. ".studymatee.id.vn" to share cookies with api.<domain>
    REMEMBER_ME_DAYS: int = 7
    AUTH_PER_MINUTE: int = 30  # R7: sign-in, sign-up and reset requests per IP address per minute
    MAX_FAILED_LOGINS: int = 5
    LOCKOUT_MINUTES: int = 5
    CHAT_PER_MINUTE: int = 20  # R7: chat requests per user per minute, protects the AI quota
    # R7: saving, re-testing or switching a student's own AI key calls the provider; per user
    AI_KEY_CHECKS_PER_HOUR: int = 10

    # Library (LIB-01, LIB-09)
    MAX_FILE_MB: int = 20
    USER_QUOTA_MB: int = 200
    CHUNK_CHARS: int = 800
    CHUNK_OVERLAP: int = 100

    # AI (docs/ai-integration.md). LLM_PROVIDER: one of stub | gemini | groq | mistral |
    # openrouter | cloudflare | github | openai | anthropic,
    # or several separated by commas, tried in order (ADR 0007), e.g. "groq,mistral,gemini"
    # v2 (ADR 0020, D9): Claude first with the team key, Gemini next. No key at all = every
    # feature runs on its algorithm path. Tests always use "stub" (tests/conftest.py)
    LLM_PROVIDER: str = "anthropic,gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_CHAT_MODEL: str = "gemini-3.5-flash"
    GEMINI_EMBED_MODEL: str = "gemini-embedding-001"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    MISTRAL_API_KEY: str = ""
    MISTRAL_MODEL: str = "mistral-small-latest"
    # Claude in the everyday chain (ADR 0016 update 2026-11-29): put "anthropic" in
    # LLM_PROVIDER. Empty key = HARD_LLM_API_KEY (the same Anthropic key)
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-haiku-5-5"
    # OpenRouter: empty model = the strongest free (":free") model the key can use
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL: str = ""
    # Cloudflare Workers AI: an API token with "Workers AI" permission plus the account id
    CLOUDFLARE_API_TOKEN: str = ""
    CLOUDFLARE_ACCOUNT_ID: str = ""
    CLOUDFLARE_MODEL: str = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    # GitHub Models: fine-grained token with "Models: read"; empty model = best that answers
    GITHUB_MODELS_TOKEN: str = ""
    GITHUB_MODELS_MODEL: str = ""
    # any other OpenAI-compatible endpoint (OpenRouter, OmniRoute, Ollama...)
    OPENAI_BASE_URL: str = ""
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = ""
    # Smart/hard tier (e.g. Claude Sonnet) + spending cap.
    HARD_LLM_PROVIDER: str = ""
    HARD_LLM_API_KEY: str = ""
    HARD_LLM_MODEL: str = "claude-sonnet-5-5"
    HARD_LLM_BASE_URL: str = "https://api.anthropic.com/v1"
    HARD_LLM_TOKEN_CAP: int = 0
    # CHT-14 (2026-11-28 trace): a lesson plan takes Claude 25-90 s; the shared 20 s timeout
    # cut every plan off, and a 6000-token cap cut a thinking plan off mid-JSON. The hard tier
    # has its own timeout, answer cap, effort level and thinking mode.
    HARD_LLM_TIMEOUT_S: float = 180.0
    HARD_LLM_MAX_TOKENS: int = 16000
    HARD_LLM_EFFORT: str = "low"  # sent as reasoning_effort; empty = the model's default
    # sent as thinking {"type": ...}; "between_tools" = no extended thinking (Claude Sonnet 5.5);
    # a model that refuses the field gets the request again without it. Empty = model default
    HARD_LLM_THINKING: str = "between_tools"
    LLM_TIMEOUT_S: float = 60.0
    LLM_MAX_RETRIES: int = 1
    LLM_COOLDOWN_S: float = 30.0  # a failed provider is tried last for this long
    RETRIEVAL_TOP_K: int = 6
    RETRIEVAL_MIN_SCORE: float = 0.25
    SCAN_AI_MAX_CHUNKS: int = 8  # LIB-03: AI checks per uploaded file; 0 = rules only

    # AI referee (A17, v2 decision D7): only results below this confidence go to AI; AI's
    # result is kept only when its metric is better by REFEREE_MARGIN (relative)
    REFEREE_CONFIDENCE_THRESHOLD: float = 0.6
    REFEREE_MARGIN: float = 0.05

    # Web search (IDEA-001 Phase 5, ADR 0011): Tavily; no key = the chat says it cannot search
    TAVILY_API_KEY: str = ""
    WEB_SEARCH_URL: str = "https://api.tavily.com/search"
    WEB_SEARCH_RESULTS: int = 4
    WEB_SEARCH_TIMEOUT_S: float = 15.0
    WEB_SEARCH_PER_DAY: int = 20  # per user, protects the free 1000 searches a month

    # Password reset & security emails (ACC-05): HTTPS APIs (port 443) work on hosts like Render
    # Free that block outbound SMTP port 587; falls back to SMTP, else server log in dev/test.
    RESEND_API_KEY: str = ""
    BREVO_API_KEY: str = ""
    MAIL_WEBHOOK_URL: str = ""
    MAIL_WEBHOOK_SECRET: str = ""
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""

    @field_validator(
        "HARD_LLM_MODEL",
        "HARD_LLM_BASE_URL",
        "HARD_LLM_TOKEN_CAP",
        "HARD_LLM_TIMEOUT_S",
        "HARD_LLM_MAX_TOKENS",
        "ANTHROPIC_MODEL",
        "SMTP_PORT",
        mode="before",
    )
    @classmethod
    def _empty_means_default(cls, value: object, info: ValidationInfo) -> object:
        """An empty `KEY=` line in .env means "use the default" (smart tier settings)."""
        if isinstance(value, str) and not value.strip():
            return cls.model_fields[info.field_name].default
        return value

    @property
    def frontend_origins(self) -> list[str]:
        """Configured frontend origins (supports comma-separated list in FRONTEND_ORIGIN)."""
        origins = [o.strip().rstrip("/") for o in self.FRONTEND_ORIGIN.split(",") if o.strip()]
        return origins or ["http://localhost:5173"]

    @property
    def primary_frontend_origin(self) -> str:
        """Primary frontend origin used for outbound links such as password reset emails."""
        return self.frontend_origins[0]


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings object."""
    return Settings()
