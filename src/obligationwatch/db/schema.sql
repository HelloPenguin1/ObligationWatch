-- ObligationWatch PostgreSQL Schema (5 Tables)
-- Safe to run multiple times thanks to IF NOT EXISTS.

-- 1. Parties: normalized legal entities (vendors, customers, landlords, etc.)
CREATE TABLE IF NOT EXISTS parties (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(255) NOT NULL,
    normalized_name VARCHAR(255) NOT NULL UNIQUE,
    contact_email   VARCHAR(255),
    party_type      VARCHAR(50),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Contracts: each ingested contract stored in Azure Blob Storage
CREATE TABLE IF NOT EXISTS contracts (
    id              SERIAL PRIMARY KEY,
    title           VARCHAR(500) NOT NULL,
    contract_type   VARCHAR(50)  NOT NULL
        CHECK (contract_type IN (
            'license', 'supply', 'service', 'distributor', 'strategic_alliance',
            'nda', 'lease'
        )),
    source_dataset  VARCHAR(50)  NOT NULL
        CHECK (source_dataset IN ('cuad', 'edgar', 'common_paper')),
    source_ref      VARCHAR(500),
    blob_uri        VARCHAR(1000),
    counterparty_id INTEGER      NOT NULL
        REFERENCES parties(id) ON DELETE RESTRICT,
    agreement_date  DATE,
    effective_date  DATE,
    expiration_date DATE,
    governing_law   VARCHAR(150),
    raw_text_hash   VARCHAR(64)  NOT NULL UNIQUE,
    status          VARCHAR(30)  NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'expired', 'terminated')),
    ingested_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- 3. Obligations: time-sensitive deadlines extracted from contracts
CREATE TABLE IF NOT EXISTS obligations (
    id                    SERIAL PRIMARY KEY,
    contract_id           INTEGER       NOT NULL
        REFERENCES contracts(id) ON DELETE CASCADE,
    responsible_party_id  INTEGER
        REFERENCES parties(id) ON DELETE SET NULL,
    obligation_type       VARCHAR(50)   NOT NULL
        CHECK (obligation_type IN (
            'expiration',
            'auto_renewal',
            'renewal_notice',
            'termination_for_convenience',
            'compliance_milestone'
        )),
    summary               TEXT          NOT NULL,
    source_clause         TEXT          NOT NULL,
    trigger_date          DATE,
    notice_window_days    INTEGER
        CHECK (notice_window_days IS NULL OR notice_window_days >= 0),
    -- PostgreSQL computes and stores action_deadline automatically:
    -- e.g. trigger_date 2026-07-01 with 30-day notice -> action_deadline 2026-06-01
    action_deadline       DATE GENERATED ALWAYS AS (
        trigger_date - COALESCE(notice_window_days, 0)
    ) STORED,
    renewal_term          VARCHAR(100),
    extraction_confidence NUMERIC(4, 3) NOT NULL
        CHECK (extraction_confidence >= 0.0 AND extraction_confidence <= 1.0),
    status                VARCHAR(30)   NOT NULL DEFAULT 'active'
        CHECK (status IN (
            'active',
            'notified',
            'pending_approval',
            'escalated',
            'resolved',
            'deferred'
        )),
    last_checked_at       TIMESTAMPTZ,
    created_at            TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- Partial index: only indexes open obligations so daily deadline scans stay fast
CREATE INDEX IF NOT EXISTS idx_obligations_upcoming
    ON obligations (action_deadline, status)
    WHERE status IN ('active', 'escalated');

-- 4. Obligation History: append-only log of every status transition
CREATE TABLE IF NOT EXISTS obligation_history (
    id              SERIAL PRIMARY KEY,
    obligation_id   INTEGER     NOT NULL
        REFERENCES obligations(id) ON DELETE CASCADE,
    previous_status VARCHAR(30),
    new_status      VARCHAR(30) NOT NULL,
    changed_by      VARCHAR(30) NOT NULL
        CHECK (changed_by IN ('ingestion', 'agent', 'human')),
    change_reason   TEXT,
    metadata        JSONB,
    changed_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Agent Decisions: full audit log of every autonomous plan/act/observe step
CREATE TABLE IF NOT EXISTS agent_decisions (
    id               SERIAL PRIMARY KEY,
    run_id           UUID         NOT NULL,
    obligation_id    INTEGER      NOT NULL
        REFERENCES obligations(id) ON DELETE CASCADE,
    step_number      INTEGER      NOT NULL CHECK (step_number >= 1),
    decision_type    VARCHAR(40)  NOT NULL
        CHECK (decision_type IN (
            'verify_clause',
            'draft_notification',
            'send_notification',
            'escalate_human',
            'defer',
            'no_op'
        )),
    confidence_score NUMERIC(4, 3)
        CHECK (confidence_score IS NULL OR (confidence_score >= 0.0 AND confidence_score <= 1.0)),
    rationale        TEXT         NOT NULL,
    tool_name        VARCHAR(100),
    tool_args        JSONB,
    tool_result      JSONB,
    action_status    VARCHAR(30)  NOT NULL
        CHECK (action_status IN (
            'executed',
            'pending_approval',
            'approved',
            'rejected',
            'failed'
        )),
    reviewed_by      VARCHAR(100),
    reviewed_at      TIMESTAMPTZ,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- Speeds up cooldown checks (avoiding duplicate alerts for the same obligation)
CREATE INDEX IF NOT EXISTS idx_agent_decisions_cooldown
    ON agent_decisions (obligation_id, created_at DESC);

-- Speeds up replaying all steps for one agent run_id
CREATE INDEX IF NOT EXISTS idx_agent_decisions_run_steps
    ON agent_decisions (run_id, step_number);
