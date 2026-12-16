"""Database layer built with plain psycopg (v3), schema.sql, and Pydantic models."""

from obligationwatch.db.connection import DatabaseConnection

__all__ = ["DatabaseConnection"]
