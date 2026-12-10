from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "change-me-in-.env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Outfit AI"
    # "production" turns on strict startup checks (see validate_production).
    environment: str = "development"
    database_url: str = "postgresql://outfit:outfit@localhost:5432/outfit_ai"

    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24 * 7

    max_upload_mb: int = 15
    max_zip_entries: int = 50
    max_zip_uncompressed_mb: int = 120
    max_image_pixels: int = 40_000_000
    max_items_per_user: int = 500

    # Behind a reverse proxy the socket peer is the proxy, not the client.
    trust_proxy_headers: bool = False
    login_max_failures: int = 8
    login_window_seconds: int = 900
    register_max_per_hour: int = 20

    demo_email: str = "demo@outfitai.app"
    # The demo's password is public, so by default visitors can browse and try
    # suggestions with it but not upload photos or destroy its content.
    demo_read_only: bool = True

    cors_origins: list[str] = ["http://localhost:5173"]

    @field_validator("database_url")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        # Several hosts hand out "postgres://", which SQLAlchemy 2 no longer accepts.
        return "postgresql://" + v[len("postgres://"):] if v.startswith("postgres://") else v

    @model_validator(mode="after")
    def validate_production(self):
        if self.environment.lower() == "production":
            if self.jwt_secret == DEFAULT_JWT_SECRET or len(self.jwt_secret) < 32:
                raise ValueError(
                    "JWT_SECRET must be set to a random string of at least 32 characters when ENVIRONMENT=production"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
