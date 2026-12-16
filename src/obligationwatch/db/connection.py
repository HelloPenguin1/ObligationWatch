"""PostgreSQL connection helper using psycopg (v3) and Azure Blob Storage check."""

from pathlib import Path

from azure.storage.blob import BlobServiceClient
import psycopg
from psycopg.rows import DictRow, dict_row

from obligationwatch.config import Settings, load_settings


class DatabaseConnection:
    """Manages connections to PostgreSQL and initializes the database schema."""

    def __init__(self, database_url: str | None = None) -> None:
        if database_url is None:
            settings: Settings = load_settings()
            database_url = settings.get_database_url()
        self.database_url = database_url

    def connect(self) -> psycopg.Connection[DictRow]:
        """Open and return a new PostgreSQL connection with dict-style rows."""
        return psycopg.connect(self.database_url, row_factory=dict_row)

    def check_connection(self) -> str:
        """Run a simple query to confirm PostgreSQL is reachable."""
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT version() AS version")
                row = cur.fetchone()
                assert row is not None
                return str(row["version"])

    def init_db(self, schema_path: Path | None = None) -> None:
        """Run schema.sql against PostgreSQL to create tables and indexes safely."""
        if schema_path is None:
            schema_path = Path(__file__).parent / "schema.sql"

        sql_text = schema_path.read_text(encoding="utf-8")
        with self.connect() as conn:
            with conn.cursor() as cur:
                cur.execute(sql_text)
            conn.commit()


def check_azure_connections() -> None:
    """Verify that both Azure PostgreSQL and Azure Blob Storage are reachable."""
    settings = load_settings()

    print("1. Checking Azure PostgreSQL connection...")
    db = DatabaseConnection(settings.get_database_url())
    pg_version = db.check_connection()
    print(f"   [OK] Connected to PostgreSQL: {pg_version.splitlines()[0]}")

    print("2. Checking Azure Blob Storage connection...")
    conn_str = settings.azure_storage_connection_string.strip()
    if not conn_str:
        raise ValueError("AZURE_STORAGE_CONNECTION_STRING is not set in .env")

    blob_service = BlobServiceClient.from_connection_string(conn_str)
    container_client = blob_service.get_container_client(settings.azure_blob_container)
    if not container_client.exists():
        raise RuntimeError(
            f"Blob container '{settings.azure_blob_container}' does not exist."
        )
    print(
        f"   [OK] Connected to Blob Storage container: '{settings.azure_blob_container}'"
    )


if __name__ == "__main__":
    check_azure_connections()
