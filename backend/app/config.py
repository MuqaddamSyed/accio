"""Application configuration and environment loading."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> None:
    """Load simple KEY=VALUE pairs from a .env file into os.environ if unset."""
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_env_file(ROOT_DIR / ".env")
_load_env_file(BACKEND_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    database_url: str
    jwt_secret: str
    jwt_algorithm: str
    jwt_expire_minutes: int
    data_dir: Path
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    cors_origins: list[str]
    confirmation_ttl_minutes: int
    simulator_interval_seconds: float
    high_value_threshold: int


def get_settings() -> Settings:
    default_db = f"sqlite:///{(BACKEND_DIR / 'twiggy.db').as_posix()}"
    data_dir = Path(os.getenv("TWIGGY_DATA_DIR", str(ROOT_DIR / "twiggy_genie_v1")))
    nvidia_key = (os.getenv("NVIDIA_API_KEY") or "").strip()
    mistral_key = (os.getenv("MISTRAL_API_KEY") or "").strip()
    api_key = (
        os.getenv("LLM_API_KEY")
        or nvidia_key
        or mistral_key
        or os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or os.getenv("GROQ_API_KEY")
        or ""
    ).strip()
    cors_raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000,*")
    cors_origins = [origin.strip() for origin in cors_raw.split(",") if origin.strip()]

    # Default to Google Gemini OpenAI-compatible endpoint; infer other providers by env/key prefix
    default_base_url = "https://generativelanguage.googleapis.com/v1beta/openai/"
    default_model = "gemini-2.5-flash"
    if nvidia_key or api_key.startswith("nvapi-"):
        default_base_url = "https://integrate.api.nvidia.com/v1"
        default_model = "qwen/qwen4-35b-a3b"
    elif mistral_key:
        default_base_url = "https://api.mistral.ai/v1"
        default_model = "mistral-small-latest"
    elif api_key.startswith("gsk_"):
        default_base_url = "https://api.groq.com/openai/v1"
        default_model = "openai/gpt-oss-120b"
    elif api_key.startswith("sk-or-"):
        default_base_url = "https://openrouter.ai/api/v1"
        default_model = "meta-llama/llama-3.3-70b-instruct"
    elif api_key.startswith("sk-") and not api_key.startswith("sk-or-"):
        default_base_url = "https://api.openai.com/v1"
        default_model = "gpt-4o-mini"

    return Settings(
        database_url=os.getenv("DATABASE_URL", default_db),
        jwt_secret=os.getenv("JWT_SECRET", "twiggy-genie-dev-secret-change-in-prod-2026"),
        jwt_algorithm="HS256",
        jwt_expire_minutes=int(os.getenv("JWT_EXPIRE_MINUTES", "10080")),
        data_dir=data_dir,
        llm_api_key=api_key,
        llm_base_url=os.getenv("LLM_BASE_URL") or default_base_url,
        llm_model=os.getenv("LLM_MODEL") or default_model,
        cors_origins=cors_origins,
        confirmation_ttl_minutes=int(os.getenv("CONFIRMATION_TTL_MINUTES", "15")),
        simulator_interval_seconds=float(os.getenv("SIMULATOR_INTERVAL_SECONDS", "6.0")),
        high_value_threshold=2000,
    )


settings = get_settings()
