"""OOP repository containing all parameterized PostgreSQL queries for ObligationWatch."""

from datetime import date, datetime, timedelta, timezone
from typing import Any
import uuid

import psycopg
from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from obligationwatch.db.models import (
    AgentDecision,
    Contract,
    Obligation,
    ObligationHistory,
    Party,
    UpcomingObligation,
)


class ObligationRepository:
    """Handles all PostgreSQL reads and writes using plain psycopg SQL queries."""

    def __init__(self, conn: psycopg.Connection[DictRow]) -> None:
        self.conn = conn

    @staticmethod
    def normalize_party_name(name: str) -> str:
        """Convert a company/party name to a clean lowercase key for deduplication."""
        return " ".join(name.strip().lower().split())

    def get_or_create_party(
        self,
        name: str,
        contact_email: str | None = None,
        party_type: str | None = None,
    ) -> Party:
        """Return an existing Party by normalized name, or insert a new one."""
        normalized = self.normalize_party_name(name)

        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM parties WHERE normalized_name = %s",
                (normalized,),
            )
            existing = cur.fetchone()
            if existing is not None:
                if contact_email and not existing["contact_email"]:
                    cur.execute(
                        "UPDATE parties SET contact_email = %s WHERE id = %s RETURNING *",
                        (contact_email, existing["id"]),
                    )
                    existing = cur.fetchone()
                    assert existing is not None
                return Party.model_validate(existing)

            cur.execute(
                """
                INSERT INTO parties (name, normalized_name, contact_email, party_type)
                VALUES (%s, %s, %s, %s)
                RETURNING *
                """,
                (name.strip(), normalized, contact_email, party_type),
            )
            row = cur.fetchone()
            assert row is not None
            return Party.model_validate(row)

    def create_contract(
        self,
        *,
        title: str,
        contract_type: str,
        source_dataset: str,
        counterparty_id: int,
        raw_text_hash: str,
        source_ref: str | None = None,
        blob_uri: str | None = None,
        agreement_date: date | None = None,
        effective_date: date | None = None,
        expiration_date: date | None = None,
        governing_law: str | None = None,
        status: str = "active",
    ) -> tuple[Contract, bool]:
        """Insert a contract idempotently using raw_text_hash.

        Returns `(contract, created)` where `created` is False if already stored.
        """
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM contracts WHERE raw_text_hash = %s",
                (raw_text_hash,),
            )
            existing = cur.fetchone()
            if existing is not None:
                return Contract.model_validate(existing), False

            cur.execute(
                """
                INSERT INTO contracts (
                    title, contract_type, source_dataset, source_ref, blob_uri,
                    counterparty_id, agreement_date, effective_date,
                    expiration_date, governing_law, raw_text_hash, status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    title,
                    contract_type,
                    source_dataset,
                    source_ref,
                    blob_uri,
                    counterparty_id,
                    agreement_date,
                    effective_date,
                    expiration_date,
                    governing_law,
                    raw_text_hash,
                    status,
                ),
            )
            row = cur.fetchone()
            assert row is not None
            return Contract.model_validate(row), True

    def create_obligation(
        self,
        *,
        contract_id: int,
        obligation_type: str,
        summary: str,
        source_clause: str,
        extraction_confidence: float,
        trigger_date: date | None = None,
        notice_window_days: int | None = None,
        renewal_term: str | None = None,
        responsible_party_id: int | None = None,
        status: str = "active",
    ) -> Obligation:
        """Insert an obligation and write its first entry in obligation_history."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO obligations (
                    contract_id, responsible_party_id, obligation_type, summary,
                    source_clause, trigger_date, notice_window_days,
                    renewal_term, extraction_confidence, status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    contract_id,
                    responsible_party_id,
                    obligation_type,
                    summary,
                    source_clause,
                    trigger_date,
                    notice_window_days,
                    renewal_term,
                    extraction_confidence,
                    status,
                ),
            )
            row = cur.fetchone()
            assert row is not None

            cur.execute(
                """
                INSERT INTO obligation_history (
                    obligation_id, previous_status, new_status, changed_by, change_reason
                )
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    row["id"],
                    None,
                    status,
                    "ingestion",
                    "Initial obligation extracted during contract ingestion.",
                ),
            )
            return Obligation.model_validate(row)

    def get_upcoming_obligations(
        self,
        as_of_date: date,
        horizon_days: int = 30,
        cooldown_days: int = 7,
    ) -> list[UpcomingObligation]:
        """Fetch open obligations due within horizon_days (or missing trigger_date).

        Joins `obligations`, `contracts`, and `parties` for full agent context,
        and skips any obligation already notified/staged/escalated within the
        last `cooldown_days` of wall-clock time.
        """
        deadline_cutoff = as_of_date + timedelta(days=horizon_days)
        cooldown_cutoff = datetime.now(timezone.utc) - timedelta(days=cooldown_days)

        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    o.*,
                    c.title         AS contract_title,
                    c.contract_type AS contract_type,
                    c.blob_uri      AS blob_uri,
                    p.name          AS counterparty_name,
                    p.contact_email AS counterparty_email
                FROM obligations o
                JOIN contracts c ON o.contract_id = c.id
                JOIN parties   p ON c.counterparty_id = p.id
                WHERE o.status IN ('active', 'escalated')
                  AND (o.action_deadline <= %s OR o.trigger_date IS NULL)
                  AND NOT EXISTS (
                      SELECT 1
                      FROM agent_decisions d
                      WHERE d.obligation_id = o.id
                        AND d.decision_type IN (
                            'send_notification', 'draft_notification', 'escalate_human'
                        )
                        AND d.action_status IN (
                            'executed', 'pending_approval', 'approved'
                        )
                        AND d.created_at >= %s
                  )
                ORDER BY o.action_deadline ASC NULLS LAST, o.id ASC
                """,
                (deadline_cutoff, cooldown_cutoff),
            )
            rows = cur.fetchall()
            return [UpcomingObligation.model_validate(row) for row in rows]

    def get_obligation_by_id(self, obligation_id: int) -> UpcomingObligation | None:
        """Fetch one obligation with joined contract and counterparty details."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    o.*,
                    c.title         AS contract_title,
                    c.contract_type AS contract_type,
                    c.blob_uri      AS blob_uri,
                    p.name          AS counterparty_name,
                    p.contact_email AS counterparty_email
                FROM obligations o
                JOIN contracts c ON o.contract_id = c.id
                JOIN parties   p ON c.counterparty_id = p.id
                WHERE o.id = %s
                """,
                (obligation_id,),
            )
            row = cur.fetchone()
            if row is None:
                return None
            return UpcomingObligation.model_validate(row)

    def get_obligation_history(self, obligation_id: int) -> list[ObligationHistory]:
        """Return all status history entries for an obligation in chronological order."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT * FROM obligation_history
                WHERE obligation_id = %s
                ORDER BY changed_at ASC, id ASC
                """,
                (obligation_id,),
            )
            rows = cur.fetchall()
            return [ObligationHistory.model_validate(row) for row in rows]

    def record_status_transition(
        self,
        *,
        obligation_id: int,
        new_status: str,
        changed_by: str,
        change_reason: str,
        metadata: dict[str, Any] | None = None,
    ) -> Obligation:
        """Update an obligation's status and append a matching obligation_history row."""
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT status FROM obligations WHERE id = %s",
                (obligation_id,),
            )
            current = cur.fetchone()
            if current is None:
                raise ValueError(f"Obligation with id={obligation_id} was not found.")

            previous_status = current["status"]

            cur.execute(
                """
                UPDATE obligations
                SET status = %s,
                    last_checked_at = NOW(),
                    updated_at = NOW()
                WHERE id = %s
                RETURNING *
                """,
                (new_status, obligation_id),
            )
            updated_row = cur.fetchone()
            assert updated_row is not None

            cur.execute(
                """
                INSERT INTO obligation_history (
                    obligation_id, previous_status, new_status,
                    changed_by, change_reason, metadata
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    obligation_id,
                    previous_status,
                    new_status,
                    changed_by,
                    change_reason,
                    Jsonb(metadata) if metadata is not None else None,
                ),
            )
            return Obligation.model_validate(updated_row)

    def log_agent_decision(
        self,
        *,
        run_id: uuid.UUID,
        obligation_id: int,
        step_number: int,
        decision_type: str,
        rationale: str,
        action_status: str,
        confidence_score: float | None = None,
        tool_name: str | None = None,
        tool_args: dict[str, Any] | None = None,
        tool_result: dict[str, Any] | None = None,
    ) -> AgentDecision:
        """Log a single plan/act/observe step into the agent_decisions audit table."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO agent_decisions (
                    run_id, obligation_id, step_number, decision_type,
                    confidence_score, rationale, tool_name,
                    tool_args, tool_result, action_status
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    run_id,
                    obligation_id,
                    step_number,
                    decision_type,
                    confidence_score,
                    rationale,
                    tool_name,
                    Jsonb(tool_args) if tool_args is not None else None,
                    Jsonb(tool_result) if tool_result is not None else None,
                    action_status,
                ),
            )
            row = cur.fetchone()
            assert row is not None
            return AgentDecision.model_validate(row)

    def get_run_audit_trail(self, run_id: uuid.UUID) -> list[AgentDecision]:
        """Return every logged decision for one agent run in step order."""
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT * FROM agent_decisions
                WHERE run_id = %s
                ORDER BY step_number ASC, id ASC
                """,
                (run_id,),
            )
            rows = cur.fetchall()
            return [AgentDecision.model_validate(row) for row in rows]
