"""Pydantic data models matching ObligationWatch's 5 PostgreSQL tables.

Each model validates and types the dictionary rows returned by `psycopg`
(with `dict_row`), keeping database layer clean and bug-resistant.
"""

from datetime import date, datetime
from typing import Any, Literal
import uuid

from pydantic import BaseModel, Field

# Allowed values mirroring the CHECK constraints in schema.sql
ContractType = Literal[
    "license",
    "supply",
    "service",
    "distributor",
    "strategic_alliance",
    "nda",
    "lease",
]
SourceDataset = Literal["cuad", "edgar", "common_paper"]
ContractStatus = Literal["active", "expired", "terminated"]

ObligationType = Literal[
    "expiration",
    "auto_renewal",
    "renewal_notice",
    "termination_for_convenience",
    "compliance_milestone",
]
ObligationStatus = Literal[
    "active",
    "notified",
    "pending_approval",
    "escalated",
    "resolved",
    "deferred",
]

ChangedBy = Literal["ingestion", "agent", "human"]
DecisionType = Literal[
    "verify_clause",
    "draft_notification",
    "send_notification",
    "escalate_human",
    "defer",
    "no_op",
]
ActionStatus = Literal[
    "executed",
    "pending_approval",
    "approved",
    "rejected",
    "failed",
]


class Party(BaseModel):
    """Row model for the `parties` table."""

    id: int
    name: str
    normalized_name: str
    contact_email: str | None = None
    party_type: str | None = None
    created_at: datetime


class Contract(BaseModel):
    """Row model for the `contracts` table."""

    id: int
    title: str
    contract_type: ContractType
    source_dataset: SourceDataset
    source_ref: str | None = None
    blob_uri: str | None = None
    counterparty_id: int
    agreement_date: date | None = None
    effective_date: date | None = None
    expiration_date: date | None = None
    governing_law: str | None = None
    raw_text_hash: str
    status: ContractStatus = "active"
    ingested_at: datetime


class Obligation(BaseModel):
    """Row model for the `obligations` table."""

    id: int
    contract_id: int
    responsible_party_id: int | None = None
    obligation_type: ObligationType
    summary: str
    source_clause: str
    trigger_date: date | None = None
    notice_window_days: int | None = Field(default=None, ge=0)
    action_deadline: date | None = None
    renewal_term: str | None = None
    extraction_confidence: float = Field(ge=0.0, le=1.0)
    status: ObligationStatus = "active"
    last_checked_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class UpcomingObligation(Obligation):
    """An Obligation enriched with joined `contracts` and `parties` context.

    Returned by the agent's upcoming-deadline scan query so the agent has
    the contract title, Blob URI, and counterparty email in one object.
    """

    contract_title: str
    contract_type: ContractType
    blob_uri: str | None = None
    counterparty_name: str
    counterparty_email: str | None = None


class ObligationHistory(BaseModel):
    """Row model for the `obligation_history` table."""

    id: int
    obligation_id: int
    previous_status: str | None = None
    new_status: str
    changed_by: ChangedBy
    change_reason: str | None = None
    metadata: dict[str, Any] | None = None
    changed_at: datetime


class AgentDecision(BaseModel):
    """Row model for the `agent_decisions` table."""

    id: int
    run_id: uuid.UUID
    obligation_id: int
    step_number: int = Field(ge=1)
    decision_type: DecisionType
    confidence_score: float | None = Field(default=None, ge=0.0, le=1.0)
    rationale: str
    tool_name: str | None = None
    tool_args: dict[str, Any] | None = None
    tool_result: dict[str, Any] | None = None
    action_status: ActionStatus
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
