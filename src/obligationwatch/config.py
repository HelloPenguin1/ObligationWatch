"""Application configuration loaded from environment variables (.env)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Holds all configuration values for ObligationWatch.

    Values are loaded automatically from a `.env` file in the project root
    or from real environment variables (such as Azure Container Apps secrets).
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = ""

    # Azure Blob Storage
    azure_storage_connection_string: str = ""
    azure_blob_container: str = "contracts"

    # Groq LLM API
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_extraction_model: str = "openai/gpt-oss-20b"
    groq_agent_model: str = "openai/gpt-oss-120b"

    # Resend Email MCP
    resend_api_key: str = ""
    notification_from_email: str = "onboarding@resend.dev"
    notification_to_email: str = ""

    def get_sqlalchemy_url(self) -> str:
        """Return DATABASE_URL using the psycopg v3 SQLAlchemy driver prefix."""
        url = self.database_url.strip()
        if not url:
            raise ValueError(
                "DATABASE_URL is not set. Add it to your .env file before connecting."
            )
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        return url


def load_settings() -> Settings:
    """Create and return a Settings instance loaded from .env / environment."""
    return Settings()
