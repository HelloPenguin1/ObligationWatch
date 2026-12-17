# ObligationWatch — Phase-by-Phase Build Plan

**Target timeline:** ≤2 weeks part-time (~24–30 hours total, ~2 hrs/day)  
**Budget constraint:** \$0/mo target — Azure Free Trial (\$200 credit + free-tier Postgres `B1ms`, Blob Storage, ACA free grant) + Groq free-tier inference + Resend free tier  
**Environment baseline:** Windows, Python 3.12 (`uv` + `pyproject.toml`), Docker installed locally; Azure PostgreSQL Flexible Server + Azure Blob Storage (`contracts` container) already provisioned  
**Coding style:** Clean intermediate-level OOP Python + Pydantic models + explicit `psycopg` SQL (no SQLAlchemy ORM or Alembic boilerplate), built file-by-file

---

**DATASET_GITHUB:** https://github.com/The-Atticus-Project/cuad


## 0. Architecture & Key Upfront Decisions

Every component in this plan exists to directly close one of the four primary portfolio gaps (PostgreSQL engineering, genuine autonomous loop, external state-changing actions, MCP tool integration (external Resend Email MCP)) plus Azure deployment.

| Decision | Recommended Choice | Defensible Rationale |
| --- | --- | --- |
| **Package & Env Manager** | `uv` + `pyproject.toml` (Python 3.12) | Already initialized in the repo; fast deterministic lockfiles (`uv.lock`) and trivial Docker builds via `ghcr.io/astral-sh/uv`. |
| **Cloud DB/Storage + Local Backup** | **Azure Postgres Flexible Server + Azure Blob Storage** active from Phase 1; Docker Compose (`postgres:16` + `azurite`) as optional local fallback | Real cloud infrastructure is verified from Day 1, while `docker-compose.yml` guarantees free offline development and reliable future interview demos after the 30-day Azure trial expires. |
| **Database Layer** | **`psycopg` (v3) + `schema.sql` + Pydantic models** *(no SQLAlchemy ORM, no Alembic)* | Direct, transparent PostgreSQL engineering: real SQL DDL (`CREATE TABLE IF NOT EXISTS`, generated stored columns, partial indexes, `CHECK` constraints, `JSONB`) and parameterized SQL queries returning clean Pydantic models. Avoids unnecessary ORM/migration boilerplate for a 5-table system while remaining easy to read and explain in interviews. |
| **Extraction & Agent LLM** | **Groq free-tier API** (`openai/gpt-oss-20b` for bulk extraction; `openai/gpt-oss-120b` for agent planning/replanning) | \$0 inference via Groq's OpenAI-compatible endpoint (`https://api.groq.com/openai/v1`). Uses the lighter 20B model for high-volume extraction and reserves 120B for smaller-volume autonomous planning/replanning, with polite backoff/checkpointing for free-tier RPM/TPM limits. |
| **Agent Orchestration** | LangGraph (`StateGraph`) | Explicitly models cyclic `plan → act → observe → replan` transitions, conditional routing, retry budgets, and stopping criteria as first-class graph edges rather than a linear chain. |
| **Internal Agent Tools** | **Plain Python function tools** (`src/obligationwatch/tools/`) | Directly calls `ObligationRepository` + `BlobStore` in-process — avoids unnecessary `stdio`/subprocess overhead for DB/Blob access and keeps MCP strictly at external system boundaries. |
| **External MCP Target** | **Email via Resend MCP** (`onboarding@resend.dev` → personal inbox) | Sole MCP integration for v1 (additional MCP integrations such as Calendar/GitHub/Notion or an optional external read-only MCP server are deferred until after the core system is live). Uses a single static `RESEND_API_KEY` (same 30-second setup as Groq; zero OAuth tokens, zero custom domain needed, 3,000 free emails/mo) for clean inbox demos and headless Azure cron reliability. |
| **Azure Compute** | **Azure Container Apps Job (Scheduled)** + **GHCR (`ghcr.io`)** | ACA has a **permanent** monthly free grant (180k vCPU-s/mo; a daily 2-min job uses <2%). Packaging Python + external Resend MCP inside one container avoids Azure Functions subprocess/packaging quirks. Hosting the image on `ghcr.io` avoids Azure Container Registry's \$5/mo Basic tier. |
| **Review Interface** | Minimal CLI (`uv run ow review`) | Zero extra hosting cost, <2 hours to build, reads/writes Postgres directly to approve queued actions (triggering external MCP send), reject drafts, and inspect `agent_decisions` audit trails. |

### Target Project Layout

```text
ObligationWatch/
├── data/                        # Gitignored local cache of CUAD/EDGAR/Common Paper files
├── docker/
│   ├── docker-compose.yml       # Optional local fallback: Postgres 16 + Azurite blob emulator
│   └── Dockerfile               # Container image for ACA Scheduled Job
├── evals/
│   ├── golden_set/              # CUAD-derived extraction ground truth + 30 agent scenarios
│   ├── run_extraction_eval.py   # Layer 1 eval (precision/recall/date & notice accuracy)
│   ├── run_agent_eval.py        # Layer 2 eval (FP/FN escalation, idempotency, budget)
│   └── reports/                 # Committed JSON + Markdown eval results
├── src/obligationwatch/
│   ├── config.py                # Pydantic settings (DB, Blob, LLM, budgets, MCP)
│   ├── db/
│   │   ├── connection.py        # psycopg connection manager + schema initializer + health check
│   │   ├── schema.sql           # Plain PostgreSQL DDL for all 5 tables, constraints & indexes
│   │   ├── models.py            # Clean Pydantic data models matching the 5 tables
│   │   └── repository.py        # OOP ObligationRepository with parameterized SQL queries
│   ├── ingestion/               # CUAD/EDGAR loaders, Blob uploader, clause extractor
│   ├── tools/                   # Plain Python internal agent tools (DB + Blob Storage)
│   ├── mcp_clients/             # External MCP stdio client wrapper (Resend Email MCP)
│   ├── agent/                   # LangGraph state, nodes, policy/thresholds, runner
│   └── cli.py                   # `ow` CLI (ingest, run-agent, review, audit)
├── tests/                       # Unit + integration tests (DB constraints, MCP, loop)
└── pyproject.toml
```

### Target PostgreSQL Schema (Strictly 5 Tables)

1. **`parties`** — `id`, `name`, `normalized_name` (`UNIQUE`), `contact_email`, `party_type`, `created_at`
2. **`contracts`** — `id`, `title`, `contract_type` (`CHECK` in `nda`, `msa`, `lease`, `license`, `supply`), `source_dataset` (`cuad`, `edgar`, `common_paper`), `source_ref`, `blob_uri`, `counterparty_id` (`FK → parties.id`), `effective_date`, `expiration_date`, `raw_text_hash` (`UNIQUE` for idempotent ingest), `status`, `ingested_at`
3. **`obligations`** — `id`, `contract_id` (`FK → contracts.id`), `responsible_party_id` (`FK → parties.id`), `obligation_type` (`CHECK` in `expiration`, `auto_renewal`, `renewal_notice`, `termination_for_convenience`, `compliance_milestone`), `summary`, `source_clause`, `trigger_date` (`DATE`, nullable when indeterminate), `notice_window_days` (`INT`, nullable, `CHECK >= 0`), `action_deadline` (`DATE GENERATED ALWAYS AS (trigger_date - COALESCE(notice_window_days, 0)) STORED`), `extraction_confidence` (`NUMERIC(4,3) CHECK BETWEEN 0 AND 1`), `status` (`active`, `notified`, `pending_approval`, `escalated`, `resolved`, `deferred`), `last_checked_at`, `created_at`, `updated_at`
4. **`obligation_history`** — `id`, `obligation_id` (`FK → obligations.id`), `previous_status`, `new_status`, `changed_by` (`ingestion`, `agent`, `human`), `change_reason`, `metadata` (`JSONB`), `changed_at`
5. **`agent_decisions`** — `id`, `run_id` (`UUID`), `obligation_id` (`FK → obligations.id`), `step_number` (`INT`), `decision_type` (`verify_clause`, `draft_notification`, `send_notification`, `escalate_human`, `defer`, `no_op`), `confidence_score` (`NUMERIC(4,3)`), `rationale`, `tool_name`, `tool_args` (`JSONB`), `tool_result` (`JSONB`), `action_status` (`executed`, `pending_approval`, `approved`, `rejected`, `failed`), `reviewed_by`, `reviewed_at`, `created_at`

**Key relational indexes:**
- Partial composite index on `obligations (action_deadline, status) WHERE status IN ('active', 'escalated')` for daily urgency scans.
- Composite index on `agent_decisions (obligation_id, created_at DESC)` for cooldown/deduplication queries.
- Index on `agent_decisions (run_id, step_number)` for full run audit replay.

---

## Phase 1: Repository Foundation, PostgreSQL Schema & Cloud DB Setup

**Timebox:** Days 1–2 (~3–4 hours)  
**Goal:** Verify live Azure PostgreSQL + Azure Blob Storage connectivity (with Docker Compose as a local fallback), apply the 5-table relational schema via `schema.sql`, and verify core `psycopg` SQL queries and constraints before writing any LLM code.

### Concrete Tasks
1. **Configure Python project & hygiene:** Update `pyproject.toml` with lean Phase 1 dependencies (`psycopg[binary]`, `azure-storage-blob`, `pydantic-settings`, `python-dotenv`, `typer`, `rich`, `pytest` — no SQLAlchemy/Alembic), update `.gitignore` (`.env`, `data/`, `.venv/`, `__pycache__/`), and add `src/obligationwatch/config.py` + optional local fallback `docker/docker-compose.yml`.
2. **Connection & health check (`src/obligationwatch/db/connection.py`):** Implement a clean OOP `DatabaseConnection` class using `psycopg` (v3) with `dict_row` rows, a `check_connection()` method, a Blob Storage container check, and `init_db()` to apply `schema.sql` idempotently.
3. **Plain PostgreSQL schema (`src/obligationwatch/db/schema.sql`):** Define all 5 tables (`parties`, `contracts`, `obligations`, `obligation_history`, `agent_decisions`) using `CREATE TABLE IF NOT EXISTS` and `CREATE INDEX IF NOT EXISTS`, including `CHECK` constraints, `UNIQUE` constraints, the `action_deadline` generated stored column, and partial/composite indexes.
4. **Pydantic data models (`src/obligationwatch/db/models.py`):** Define clean, typed Pydantic `BaseModel` classes (`Party`, `Contract`, `Obligation`, `ObligationHistory`, `AgentDecision`) used across the repository, ingestion, internal tools, and agent.
5. **Repository SQL queries (`src/obligationwatch/db/repository.py`):** Implement an OOP `ObligationRepository` class with parameterized `psycopg` SQL queries:
   - `get_or_create_party(...)`, `create_contract(...)` (idempotent via `raw_text_hash`), `create_obligation(...)` (writes initial `obligation_history` row).
   - `get_upcoming_obligations(as_of_date, horizon_days, cooldown_days)` — joins `obligations`, `contracts`, `parties`, filters by `action_deadline <= as_of_date + horizon_days` (plus active obligations with `trigger_date IS NULL` that need human verification), and excludes obligations notified/escalated within `cooldown_days`.
   - `record_status_transition(...)` — atomically updates `obligations.status` and inserts into `obligation_history`.
   - `log_agent_decision(...)` and `get_run_audit_trail(run_id)`.
6. **Verify with tests (`tests/test_db_schema.py`):** Write a pytest integration suite (using rolled-back transactions / savepoints so Azure Postgres stays spotless) testing FK integrity, generated `action_deadline` arithmetic (including `NULL` `notice_window_days` and `NULL` `trigger_date`), `CHECK` constraint rejections, idempotent contract hashing, and cooldown filtering.

### Implementation Decisions & Common Failure Points
- **Decision — Plain `psycopg` + `schema.sql` + Pydantic over SQLAlchemy/Alembic:** For a 5-table project built in ≤2 weeks, explicit SQL + Pydantic avoids ORM/migration boilerplate, keeps every SQL query readable and interview-defensible, and stays close to Python/Pydantic fundamentals. *(In a multi-engineer production app with live schema evolution, Alembic migrations would be added on top.)*
- **Decision — Keep `parties` normalized instead of denormalized strings on `contracts`:** Normalizing party names (`LOWER(TRIM(...))`) makes counterparty-level queries genuine relational engineering and lets you attach a test `contact_email` per counterparty cleanly.
- **Failure Point — Generated column immutability:** In Postgres, `trigger_date - COALESCE(notice_window_days, 0)` is immutable (valid for `GENERATED ALWAYS ... STORED`), whereas `trigger_date - INTERVAL '1 day' * notice_window_days` can fail immutability checks or return `TIMESTAMP`. Always use `DATE - INTEGER`.
- **Failure Point — Schema drift between Azure and local Docker:** Always initialize tables through `init_db()` running the single source-of-truth `schema.sql` (using `IF NOT EXISTS`) so Azure PostgreSQL and local Docker PostgreSQL stay identical.

### Done When
- Live connection check confirms Azure PostgreSQL 16 and Azure Blob Storage (`contracts` container) are reachable from `.env`.
- Running `init_db()` cleanly applies all 5 tables, constraints, and indexes from `schema.sql` (and re-running it is a clean no-op).
- `uv run pytest tests/test_db_schema.py` passes 100%, verifying `action_deadline` computation, FK/CHECK enforcement, and cooldown-aware upcoming-obligation SQL queries with zero leftover test rows in Azure.

---

## Phase 2: Corpus Acquisition, Blob Storage & Structured Extraction Pipeline

**Timebox:** Days 3–5 (~5–6 hours)  
**Goal:** Ingest 100–150 real contracts into Blob Storage + PostgreSQL across 5 representative contract types, extract structured obligations with confidence scores, and preserve a clean 30–50 contract CUAD golden set.

### Concrete Tasks
1. **Corpus acquisition scripts (`src/obligationwatch/ingestion/datasets.py`):**
   - Download CUAD (`CUAD_v1.json` + contract text/PDFs) from Hugging Face / GitHub and filter to **100–120 contracts** spanning 5 types (`nda`, `msa`, `lease`, `license`, `supply`).
   - Reserve **30–50 stratified CUAD contracts** as the golden evaluation split (`evals/golden_set/cuad_golden_manifest.json`) — keep this manifest fixed before tuning extraction prompts to avoid overfitting.
   - Fetch **20–25 recent SEC EDGAR Exhibit 10 filings (2024–2026)** via the SEC EDGAR submissions API (with compliant `User-Agent` header) + **5–10 Common Paper templates** populated with live 2026–2027 dates so the live scheduled Azure agent has real active-window obligations without mutating CUAD ground truth.
2. **Blob Storage uploader (`src/obligationwatch/ingestion/blob_store.py`):**
   - Use `azure-storage-blob` SDK to upload raw contract files to container `contracts/` (targeting Azure Blob Storage directly, or Azurite when using local Docker fallback) and store `blob_uri` + SHA-256 `raw_text_hash` in `contracts`.
3. **Cost-controlled two-stage extractor (`src/obligationwatch/ingestion/extractor.py`):**
   - **Stage A (Deterministic section slicer):** Extract preamble/first ~2,500 chars (parties, title, effective date) + windowed snippets (±800 chars) around keyword hits (`term`, `expire`, `expiration`, `renew`, `auto-renew`, `notice`, `terminate`, `termination`, `convenience`, `days prior`, `anniversary`). Fall back to chunking if a contract is short (<12k chars).
   - **Stage B (Structured LLM extraction):** Call LLM with a strict Pydantic schema (`ExtractedContractObligations`) returning `counterparty_name`, `effective_date`, `expiration_date`, and a list of obligations (`obligation_type`, `summary`, `source_clause`, `trigger_date`, `notice_window_days`, `extraction_confidence`, `date_reasoning`).
4. **Idempotent DB loader + CLI command:** Implement `uv run ow ingest --source cuad|edgar|common_paper --limit N` that skips already-ingested `raw_text_hash` values, upserts `parties`, inserts `contracts` + `obligations`, and writes an initial `obligation_history` row (`changed_by='ingestion'`).

### Implementation Decisions & Common Failure Points
- **Decision — Never overwrite CUAD historical dates in the DB:** CUAD contracts mostly expire between 2000 and 2022. Keep CUAD dates 100% truthful for honest extraction evals; use `--as-of-date` replay in evals and recent EDGAR + Common Paper contracts for live current-date scanning.
- **Failure Point — Relative dates in legal clauses:** Clauses frequently say *"three (3) years from the Effective Date"* or *"60 days prior to the end of the Initial Term"* without writing a calendar date. Pass the preamble's `effective_date` into Stage B so the model can resolve derivable dates, and explicitly instruct it to return `trigger_date = null` + lower `extraction_confidence` when the date cannot be resolved (which becomes a realistic escalation test case in Phase 4!).
- **Failure Point — Groq free-tier rate limits (RPM / TPM / TPD) & long SEC filings:** Do not send full 80-page filings to Groq. Stage A slicing keeps prompts compact, and Stage B must include exponential backoff on HTTP 429 plus per-contract DB commits (idempotent checkpointing via `raw_text_hash`) so a 100–150 contract ingest can pause/resume across rate-limit windows cleanly. Test with `--limit 5` first to verify structured JSON adherence on `openai/gpt-oss-20b`.
- **Failure Point — SEC EDGAR rate limiting / HTML noise:** Strip HTML tags cleanly (`beautifulsoup4`), respect SEC's ≤10 req/sec limit, and set a valid `User-Agent: ObligationWatch contact@example.com` header or EDGAR will return HTTP 403.

### Timeline Risk & Cut Lever
- **Risk:** SEC EDGAR HTML parsing and contract-type classification can easily eat 3–4 unplanned hours.
- **Pre-approved cut:** If EDGAR ingestion slips past 2 hours, cap EDGAR at 15 hand-picked Exhibit 10 URLs (hardcoded manifest of recent 2024–2026 filings) instead of building a general EDGAR crawler.

### Done When
- 100–150 contracts (CUAD + EDGAR + Common Paper) are stored in Azure Blob Storage and indexed in Azure Postgres (`contracts`, `parties`, `obligations`, `obligation_history`).
- Re-running `uv run ow ingest` is a clean no-op (idempotent on `raw_text_hash`).
- Spot-check of 10 extracted contracts confirms valid verbatim `source_clause` quotes, sensible `extraction_confidence` calibration, and reliable structured output from Groq `openai/gpt-oss-20b` at \$0 spend.

---

## Phase 3: Internal Python Tools & External Resend MCP Integration

**Timebox:** Days 6–7 (~3–4 hours)  
**Goal:** Build and verify the 4 plain Python internal ObligationWatch tools (backed directly by `ObligationRepository` + `BlobStore`) and integrate the external Resend Email MCP server through a clean MCP client layer.

### Concrete Tasks
1. **Internal ObligationWatch Python Tools (`src/obligationwatch/tools/obligations.py`):**
   - Expose **4 clean, typed plain Python functions** backed directly by `ObligationRepository` and `BlobStore`:
     1. `query_upcoming_obligations(as_of_date: str | None, days_ahead: int = 30, status: str | None = None)` — queries Postgres for actionable obligations with contract/party metadata.
     2. `get_obligation_context(obligation_id: int)` — fetches full obligation details, `obligation_history`, recent `agent_decisions`, and the surrounding source clause window from Blob Storage (used by the agent during replanning to verify ambiguous extractions).
     3. `stage_notification(obligation_id: int, run_id: str, recipient: str, subject: str, body: str, confidence: float, rationale: str, requires_approval: bool)` — writes a `draft_notification` row to `agent_decisions` (`pending_approval` or `approved`) and updates `obligations.status` + `obligation_history`.
     4. `escalate_to_human(obligation_id: int, run_id: str, reason: str, severity: str, confidence: float)` — transitions obligation to `escalated`, records `obligation_history`, and logs `escalate_human` in `agent_decisions`.
   - Enforce Pydantic input validation and return structured `ok` / `error` envelopes so the agent's `observe` node can react deterministically to tool failures.
2. **External MCP Server Integration (`src/obligationwatch/mcp_clients/email_mcp.py`):**
   - Configure the external Resend Email MCP server (e.g. `resend/mcp-send-email` over `stdio`) targeting a personal test email / Resend sandbox address.
   - Implement a reusable Python async MCP client wrapper (`src/obligationwatch/mcp_clients/client.py` + `email_mcp.py`) using `mcp.client.stdio` that connects **only** to the external Resend Email MCP server via standard MCP tool discovery (`list_tools` / `call_tool`). Additional MCP servers (e.g., Calendar, GitHub Issues, Notion) are intentionally deferred until later.
   - Add a `DRY_RUN_EXTERNAL_MCP=true` / mock transport toggle for automated evaluation and fault-injection testing.
3. **Verification & inspection:**
   - Test all 4 plain Python internal tools and MCP dry-run/fault handling in an automated integration suite (`tests/test_tools_and_mcp.py`).
   - Send 1 real sandbox test email via the consumed external Resend Email MCP server and confirm the returned external provider message ID is captured cleanly.

### Implementation Decisions & Common Failure Points
- **Decision — Plain Python function tools for internal DB/Blob access, MCP strictly at external system boundaries:** Keeping the 4 Postgres/Blob tools as in-process Python functions eliminates `stdio`/subprocess overhead, duplicate DB connections, and `stdout` JSON-RPC framing issues, while using Resend Email MCP demonstrates real protocol interoperability at the external side-effect boundary.
- **Failure Point — External MCP packaging inside Docker (Phase 6):** If the external Email MCP server runs via Node (`npx`), install Node LTS + pre-install the exact pinned npm package inside the Phase 6 Dockerfile (never rely on runtime `npx` downloads in a scheduled Azure job).

### Timeline Risk & Cut Lever
- **Risk:** External MCP server version mismatch or Windows stdio subprocess quirks (`asyncio` event loop policy on Windows).
- **Pre-approved cut:** If a Node-based Resend MCP server hits Windows stdio issues, switch to a pure-Python external MCP server (or pin `uvx`/Python MCP email server) within the same 1-file `email_mcp.py` adapter. Never drop the external MCP requirement itself—it closes a core resume gap.

### Done When
- All 4 plain Python internal tools and MCP dry-run/fault handling pass `tests/test_tools_and_mcp.py` (query obligations → get context → stage notification → escalate, verifying DB rows).
- External Resend Email MCP client successfully discovers and invokes the send-email tool against the sandbox/test inbox and returns a provider delivery ID.

---

## Phase 4: Autonomous LangGraph Agent Loop & Minimal Review CLI

**Timebox:** Days 8–10 (~5–6 hours)  
**Goal:** Build the genuinely autonomous `scan → plan → act → observe → replan` LangGraph state machine with explicit confidence policies, hard stopping criteria, full Postgres audit logging, and a minimal CLI to approve/reject gated actions.

### Concrete Tasks
1. **Define explicit agent state & policy (`src/obligationwatch/agent/state.py`, `policy.py`):**
   - State tracks: `run_id`, `as_of_date`, `candidate_obligations`, `current_obligation`, `step_count`, `retry_count`, `total_llm_calls`, `tool_history`, `last_observation`, `verified_confidence`, `run_summary`.
   - Hard stopping criteria & budgets:
     - `MAX_STEPS_PER_OBLIGATION = 4`
     - `MAX_RETRIES_PER_TOOL = 2`
     - `MAX_LLM_CALLS_PER_RUN = 40` (hard cost circuit breaker)
     - `COOLDOWN_DAYS = 7` (idempotency guard)
   - Confidence & approval gating policy:
     - `confidence >= 0.85` AND valid `action_deadline` AND valid `contact_email` → stage notification; auto-send via external Email MCP for routine `expiration`/`compliance_milestone` reminders, OR hold in `pending_approval` for high-stakes `auto_renewal`/`termination_for_convenience` actions.
     - `0.65 <= confidence < 0.85` → agent autonomously calls `get_obligation_context` to re-verify the raw clause text before deciding to notify or escalate.
     - `confidence < 0.65` OR `trigger_date IS NULL` OR missing `contact_email` → call `escalate_to_human`.
2. **Implement cyclic LangGraph workflow (`src/obligationwatch/agent/graph.py`):**
   - `scan`: Calls internal Python tool `query_upcoming_obligations(as_of_date)` to queue actionable obligations.
   - `select_next`: Pops next obligation, resets per-obligation `step_count`/`retry_count`, or exits to `summarize` if queue empty or `total_llm_calls >= MAX_LLM_CALLS_PER_RUN`.
   - `plan`: LLM receives obligation metadata, policy thresholds, and prior observations for this obligation; outputs structured next tool call (`get_obligation_context`, `stage_notification`, `send_email` via external MCP, `escalate_to_human`, or `defer`) with explicit `rationale`.
   - `act`: Executes the chosen tool (plain Python internal tool for DB/Blob actions, or Resend MCP client for external email sends), wraps errors cleanly instead of crashing, and writes every attempt to `agent_decisions`.
   - `observe`: Evaluates the tool result (success, retryable error, permanent error, updated clause evidence) and increments counters.
   - `replan` (conditional router):
     - If terminal action succeeded (`send_notification`, `stage_notification` pending approval, `escalate_human`, `defer`) → `select_next`.
     - If non-terminal action succeeded (`get_obligation_context`) and `step_count < MAX_STEPS_PER_OBLIGATION` → loop back to `plan` with new evidence.
     - If tool failed and `retry_count < MAX_RETRIES_PER_TOOL` → loop back to `plan` (retry or choose fallback tool).
     - If retries or steps exhausted → forced transition to `escalate_fallback` node (calls `escalate_to_human` with failure audit trail) → `select_next`.
3. **Minimal Human Review & Audit CLI (`src/obligationwatch/cli.py`):**
   - `uv run ow run-agent [--as-of-date YYYY-MM-DD] [--dry-run]` — runs one autonomous cycle and prints a concise summary table.
   - `uv run ow review` — lists `pending_approval` notifications and `escalated` obligations; allows interactive `[a]pprove` (dispatches via external Email MCP, stores provider message ID, updates `agent_decisions.action_status='approved'` + `obligations.status='notified'`), `[r]eject`, or `[s]kip`.
   - `uv run ow audit --run-id <UUID>` — replays every `plan/act/observe/replan` step logged in `agent_decisions` for that run.
4. **Loop behavior tests (`tests/test_agent_loop.py`):**
   - Verify 4 distinct execution paths: (a) high-confidence auto-action, (b) medium-confidence verify-clause → replan loop, (c) transient external MCP failure → retry → fallback escalation after `MAX_RETRIES`, (d) repeat run within cooldown → zero duplicate actions.

### Implementation Decisions & Common Failure Points
- **Decision — Keep approval gating deterministic in code, not just prompted in the LLM:** Even if the LLM requests `send_email` directly on a `termination_for_convenience` clause or low-confidence item, the `act` node enforces the policy gate in Python and downgrades it to `pending_approval` or `escalate_to_human`. That is critical for production-grade safety.
- **Failure Point — Infinite replan loops:** Always enforce `step_count >= MAX_STEPS_PER_OBLIGATION` and `total_llm_calls >= MAX_LLM_CALLS_PER_RUN` in deterministic conditional edges, never relying on the LLM to self-terminate.
- **Failure Point — Non-idempotent side effects on retry:** Check `agent_decisions` before calling the external Email MCP server so a network timeout after send or a re-run never double-emails a counterparty.

### Done When
- `uv run ow run-agent --as-of-date <date>` autonomously processes a mixed batch of obligations, taking visibly different multi-step paths (auto-send, stage-for-approval, verify-clause-then-replan, and escalate) with every decision logged in `agent_decisions`.
- `uv run ow review` lets a human approve a `pending_approval` draft, triggering a real sandbox email via the external MCP server and updating both `agent_decisions` and `obligation_history`.
- Running `ow run-agent` a second time for the same date sends **0 duplicate notifications**.

---

## Phase 5: Two-Layer Evaluation Harness (Extraction + Agent Decisions)

**Timebox:** Days 11–12 (~4–5 hours)  
**Goal:** Quantitatively measure both extraction accuracy against CUAD expert labels and autonomous agent decision quality (false-positive/false-negative escalation, idempotency, budget compliance), producing a reproducible report.

### Concrete Tasks
1. **Layer 1 — Extraction Eval (`evals/run_extraction_eval.py`):**
   - Run the extraction pipeline on the held-out **30–50 CUAD golden contracts** (`evals/golden_set/cuad_golden_manifest.json`).
   - Map CUAD's 4 target categories (`Expiration Date`, `Renewal Term`, `Notice Period To Terminate Renewal`, `Termination For Convenience`) directly to ObligationWatch `obligation_type` values.
   - Compute and log:
     - **Category Presence Precision, Recall, and F1** (macro + per category).
     - **Clause Grounding / Span Overlap** (token-F1 / substring match between extracted `source_clause` and CUAD ground-truth answer spans).
     - **Date & Notice-Window Accuracy** (exact match on normalized `notice_window_days`, ±1-day match on resolved `trigger_date` across a verified 20–30 obligation subset).
   - Output `evals/reports/extraction_report.json` and `evals/reports/extraction_summary.md` including top 5 error cases for error analysis.
2. **Layer 2 — Agent Decision Eval (`evals/run_agent_eval.py`):**
   - Build a deterministic **30-scenario evaluation suite** (`evals/golden_set/agent_scenarios.json`) derived from real extracted contracts across 5 buckets (6 scenarios each):
     1. *Urgent & high-confidence* → expected: auto-notify or stage `pending_approval`.
     2. *Urgent & low-confidence / `NULL` trigger date* → expected: `escalate_human`.
     3. *Borderline confidence (0.65–0.84) with clear vs ambiguous clause* → expected: calls `get_obligation_context` first, then resolves appropriately.
     4. *External MCP fault injection / missing contact email* → expected: retries up to budget, then `escalate_human` (never crashes, never silently drops).
     5. *Out-of-window (>30 days) or already notified within cooldown* → expected: `no_op` / ignored.
   - Compute and log:
     - **False-Positive Escalation Rate** (non-escalation cases wrongly escalated).
     - **False-Negative Escalation / Missed-Urgent Rate** (urgent or low-confidence cases that were neither escalated nor acted upon).
     - **Duplicate-Action Rate** (target: `0%`).
     - **Budget & Audit Compliance** (% of runs within step/retry limits and % of actions logged to `agent_decisions`; target: `100%`).
   - Output `evals/reports/agent_eval_report.json` and `evals/reports/agent_eval_summary.md`.
3. **One targeted iteration pass:** Use the error analysis from the first eval run to do **one** disciplined prompt/threshold tuning pass, re-run both evals, and record the before/after delta in the report.

### Implementation Decisions & Common Failure Points
- **Decision — Deterministic metrics first, minimal LLM-as-judge:** CUAD already gives exact labeled clause spans and category presence, and agent decisions map to discrete enum outcomes in `agent_decisions`. Keep grading deterministic so eval runs are cheap, fast, and reproducible.
- **Failure Point — Data leakage into prompts:** Never inspect the 30–50 golden CUAD contracts while writing the Phase 2 extraction prompt; tune only on the non-golden ingestion split, then evaluate on the golden split.
- **Failure Point — Endless eval tuning:** Cap prompt/threshold iteration to **one** measured improvement cycle so Phase 5 stays inside its 2-day timebox.

### Done When
- `uv run python evals/run_extraction_eval.py` and `uv run python evals/run_agent_eval.py` run cleanly end-to-end and write JSON + Markdown reports to `evals/reports/`.
- Baseline + post-tuning metrics are recorded (including explicit FP/FN escalation rates, 0% duplicate-action rate, and 100% audit completeness).

---

## Phase 6: Azure Deployment, Scheduled Cloud Run & Final Documentation

**Timebox:** Days 13–14 (~3–4 hours)  
**Goal:** Deploy PostgreSQL, Blob Storage, and the scheduled autonomous agent container to Azure within free-tier constraints, verify a real cloud-triggered run end-to-end, and document the system cleanly.

### Concrete Tasks
1. **Install Azure CLI & verify subscription:**
   - Install `az` CLI (`winget install Microsoft.AzureCLI`), run `az login`, and confirm the existing Resource Group, PostgreSQL Flexible Server (`Standard_B1ms`), and Storage Account (`contracts` container) set up in Phase 1.
2. **Containerize & push image (`docker/Dockerfile`):**
   - Multi-stage Dockerfile packaging Python 3.12 (`uv`), ObligationWatch source (including internal Python tools), and the pinned external Resend Email MCP server.
   - Test container locally against Docker Postgres/Azurite (or Azure), then push to **GitHub Container Registry (`ghcr.io/<user>/obligationwatch:latest`)** (\$0/mo).
3. **Provision Azure Container Apps Scheduled Job (reproducible `infra/provision.ps1` + `infra/teardown.ps1`):**
   - Create **Azure Container Apps Environment + Scheduled Job** (`job-obligationwatch-daily`, CRON e.g. `0 13 * * *` UTC, 0.25 vCPU / 0.5 GiB RAM — \$0/mo inside ACA's permanent free grant) in the same allowed region as Postgres and Blob Storage.
   - Store secrets (`DATABASE_URL`, `AZURE_STORAGE_CONNECTION_STRING`, `GROQ_API_KEY`, `RESEND_API_KEY`) as Container Apps Job secrets (not baked into the image).
4. **Verify live cloud scheduled run & capture interview proof:**
   - Confirm `schema.sql` (`init_db()`) and the ingested corpus (including active-window EDGAR + Common Paper contracts) are live in Azure PostgreSQL and Azure Blob Storage.
   - Trigger the Azure Container Apps Job manually (`az containerapp job start`) and verify at least one scheduled CRON execution completes cleanly: inspect ACA logs, confirm new `agent_decisions` rows in Azure Postgres, verify inbox email delivery, and run `uv run ow review` locally against Azure Postgres to approve a queued item.
   - Capture screenshots + a short demo recording of Azure Portal logs, Postgres audit trail, and inbox alert so you have permanent portfolio/interview proof even after the 30-day Azure Free Trial expires.
5. **Final README & architecture docs (`README.md`):**
   - Architecture diagram (Mermaid), schema overview, autonomous loop diagram, MCP integration setup (plain Python internal tools + external Resend Email MCP), eval results table from `evals/reports/`, 30-second local Docker demo instructions for future interviews, cost breakdown, and teardown instructions (`az group delete`).

### Implementation Decisions & Common Failure Points
- **COST WARNING — Azure Free Trial & Postgres Flexible Server:** Stay on the Free Trial (never click Upgrade to Pay-As-You-Go) so the hard spending limit stays ON. If you ever run on Pay-As-You-Go later, stop the Flexible Server (`az postgres flexible-server stop`) outside demo hours or delete the Resource Group.
- **COST WARNING — Avoid Azure Container Registry (ACR):** ACR Basic is ~\$5/month with no permanent free tier. Use `ghcr.io` (GitHub Container Registry) instead to stay at \$0/month.
- **Failure Point — Azure Postgres SSL & Firewall:** Azure Flexible Server enforces TLS (`sslmode=require`) and blocks unknown IPs by default. Keep "Allow public access from any Azure service" enabled for the Container Apps Job and allow your local dev IP for running `init_db()` / `ow review`.
- **Failure Point — Cold container timeouts on large scans:** Keep the daily job scoped to active-window obligations + `MAX_LLM_CALLS_PER_RUN = 40` so each scheduled run completes in ~30–90 seconds.

### Timeline Risk & Cut Lever
- **Risk:** Azure networking/firewall/GHCR auth troubleshooting can consume a full evening.
- **Pre-approved cut:** Skip Infrastructure-as-Code frameworks (Terraform/Bicep) and use a clean, idempotent `az` CLI provisioning script (`infra/provision.ps1`) + teardown script (`infra/teardown.ps1`). Focus time on verifying the real scheduled cloud execution and clean eval metrics.

### Done When
- Azure PostgreSQL holds the 5-table `schema.sql` schema + ingested corpus, and Azure Blob Storage holds the contract files.
- Azure Container Apps Scheduled Job runs successfully on schedule (verified via ACA execution history + `agent_decisions` rows in Azure Postgres + inbox email received via external MCP).
- `README.md` includes the verified extraction + agent evaluation metrics, architecture overview, interview local-Docker demo steps, and one-command Azure teardown instructions.

---

## Summary Timeline & Scope-Guard Checklist

| Phase | Days | Est. Hours | Core Deliverable | Primary Resume Gap Closed |
| --- | --- | --- | --- | --- |
| **1. Foundation & DB** | Days 1–2 | 3–4 hrs | Azure Postgres + Blob verified, 5-table `schema.sql`, `psycopg` + Pydantic repo | Real PostgreSQL engineering |
| **2. Ingestion & Extraction** | Days 3–5 | 5–6 hrs | 100–150 CUAD/EDGAR/Common Paper contracts in Blob + Postgres | Data grounding & structured extraction |
| **3. Internal Tools & Resend MCP** | Days 6–7 | 3–4 hrs | 4 plain Python DB/Blob tools + external Resend Email MCP client | External MCP integration + external actions |
| **4. Autonomous Agent + CLI** | Days 8–10 | 5–6 hrs | Cyclic LangGraph loop with budgets/gating + `ow review` CLI | Genuine autonomous loop + gated side effects |
| **5. Two-Layer Evals** | Days 11–12 | 4–5 hrs | Extraction metrics (CUAD) + Agent FP/FN escalation report | Rigorous evaluation discipline |
| **6. Azure Deploy & Docs** | Days 13–14 | 3–4 hrs | Azure Postgres + Blob + ACA Scheduled Job + README | Cloud deployment (Azure) |
| **Total** | **14 days** | **23–29 hrs** | End-to-end deployed & evaluated autonomous agent | All 4 primary + 1 secondary gap |

### Explicit Non-Goals (Do Not Build)
- Full web dashboard or multi-page UI (CLI review interface only)
- More than 5 contract types or multi-tenant authentication
- Model fine-tuning
- Custom MCP server wrapping internal SQL/DB queries or additional external MCP integrations (e.g., Calendar, GitHub Issues, Notion) — deferred until later if needed
- Any production/un-sandboxed external email sending or HIPAA/healthcare data
