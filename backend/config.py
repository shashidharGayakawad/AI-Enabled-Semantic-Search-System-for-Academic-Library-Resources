import os

from dotenv import load_dotenv

load_dotenv()

APP_ENV = os.getenv("APP_ENV", "development").lower()  # set to "production" when deploying

DEFAULT_JWT_SECRET = "dev-secret-change-me"
DEFAULT_ADMIN_PASSWORD = "admin12345"
JWT_SECRET = os.getenv("JWT_SECRET", DEFAULT_JWT_SECRET)
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@university.edu")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD)

# --- LLM (RAG answers, summaries, query suggestions) ---
# Provider: gemini (free tier available), groq (free tier available), ollama (local, free), anthropic (paid)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").lower()
_anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
# A Google key pasted on the ANTHROPIC_API_KEY line is accepted too (Google keys start with "AIza" or "AQ").
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "") or (_anthropic_key if _anthropic_key.startswith(("AIza", "AQ")) else "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-flash-lite-latest")  # used when the main model is overloaded (503)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "60"))
AI_RATE_LIMIT_PER_MIN = int(os.getenv("AI_RATE_LIMIT_PER_MIN", "10"))  # per user; protects free-tier quotas

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))

LOAN_DAYS = int(os.getenv("LOAN_DAYS", "15"))  # a borrowed copy is due back this many days after collection

CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]


def validate_for_production() -> None:
    """Refuse to start a production deployment that still uses the well-known development secrets."""
    if APP_ENV != "production":
        return
    problems = []
    if JWT_SECRET == DEFAULT_JWT_SECRET or len(JWT_SECRET) < 32:
        problems.append("JWT_SECRET must be set to a random value of at least 32 characters")
    if ADMIN_PASSWORD == DEFAULT_ADMIN_PASSWORD:
        problems.append("ADMIN_PASSWORD must be changed from the default")
    if problems:
        raise RuntimeError("Refusing to start in production: " + "; ".join(problems))
