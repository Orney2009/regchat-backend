from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Application Configuration
    APP_NAME: str = "RegChat API"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False
    
    # API Settings
    API_V1_STR: str = "/api/v1"
    
    # LLM Provider Configuration
    # Can be 'google', 'openai', or 'anthropic'
    DEFAULT_LLM_PROVIDER: str = "google"
    DEFAULT_CHAT_MODEL: str = "gemma-4-26b-a4b-it"
    DEFAULT_EMBEDDING_MODEL: str = "gemini-embedding-001"
    DEFAULT_EMBEDDING_DIMENSIONS: int = 1536
    
    # API Keys
    GEMINI_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None
    
    # Supabase Configuration
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""
    STORAGE_BUCKET: str = "regulations"
    SHEETS_BUCKET: str = "sheets"
    
    # Celery / Redis
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    # Ingestion Batch Config
    BATCH_SIZE: int = 50

    # FastAPI lit le corps multipart avant de résoudre l'auth : sans plafond,
    # un anonyme peut faire bufferiser un fichier arbitraire avant son 401.
    MAX_ADMIN_REQUEST_BYTES: int = 50 * 1024 * 1024

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )


settings = Settings()
