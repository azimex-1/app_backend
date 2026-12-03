from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # postgresql+asyncpg://user:password@host:5432/dbname
    DATABASE_URL: str
    SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 600  # 10 hours (one shift)
    JWT_ALGORITHM: str = "HS256"
    ENVIRONMENT: str = "development"
    # Path to your Firebase service-account JSON (keep it out of git)
    FIREBASE_CREDENTIALS: str | None = None

    # Where uploaded files (HR documents, etc.) are stored on disk. Swap this
    # for object storage (S3/Backblaze) later by replacing app/core/storage.py.
    UPLOAD_DIR: str = "var/uploads"
    MAX_UPLOAD_BYTES: int = 15 * 1024 * 1024  # 15 MB


settings = Settings()