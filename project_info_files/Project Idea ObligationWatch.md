# Project Idea: ObligationWatch

## Autonomous Contract Obligation & Compliance Agent

*A brief for a coding agent (e.g. Claude Code) to turn into a phase-by-phase build plan.*

---

## 1. Problem Statement

Companies and law firms manage portfolios of contracts — vendor agreements, leases, SaaS/MSA contracts, NDAs, licensing deals — that contain embedded obligations with real deadlines: renewal notice windows, payment milestones, compliance deadlines, SLA triggers, termination-for-convenience windows. These get missed routinely in practice: unwanted auto-renewals, triggered penalty clauses, termination windows closing unnoticed. This is a known pain point in legal operations (adjacent to what commercial legal-ops tools and legal AI companies already monetize).

**What this project builds:** not a chatbot that answers questions about contracts, but an **agent that runs continuously, decides what needs attention, and takes action** — ingesting new contracts, extracting structured obligations, monitoring a live obligation store on a recurring schedule, and autonomously deciding when and how to notify, escalate, or defer, within defined budgets and stopping criteria.

The core differentiator from a typical RAG/QA portfolio project: the headline behavior is **ongoing autonomous state-changing action over time**, not single-turn question answering.

---

## 2. Why This Project (Resume Gap Justification)

This project is explicitly scoped to close four specific, named gaps in my current portfolio. Each technology below is included *because* it addresses one of these gaps — not for technology's own sake.

| Gap in current resume | How this project closes it |
| --- | --- |
| **No real relational database engineering** — all prior projects use Neo4j/Qdrant/ChromaDB/FAISS, zero PostgreSQL in a substantial role | Postgres is the system of record: real schema with foreign-key relationships (`contracts` → `obligations` → `parties`, plus an `agent_decisions` audit log), real queries driving agent decisions — not a vector-store afterthought |
| **"Multi-agent" work so far is deterministic/orchestrated** (router → retriever → ranker → synthesizer), not a genuine autonomous loop | This project requires an explicit plan → act → observe → replan loop with dynamic tool selection based on confidence/state, and defined stopping criteria (retry budget, confidence threshold, escalation after N failures) — not a fixed pipeline |
| **No tool-use that changes external state** — all prior work is retrieval-in, answer-out | The agent must take real actions with side effects: drafting/sending notifications, creating calendar holds, writing escalation records — gated by human approval where appropriate |
| **No MCP experience** | The agent must expose its own actions as MCP tools (building an MCP server), and separately consume at least one external/pre-built MCP server (e.g. email or calendar) — demonstrating both directions, not just one |

**Secondary gap also addressed:** no Azure exposure to date (GCP only) — this project should deploy to Azure rather than running purely locally.

---

## 3. Technology Stack & Justification

- **PostgreSQL** (Azure Database for PostgreSQL, managed) — relational system of record. Must have genuine relationships and be queried directly by agent logic to decide what needs action.
- **Agent orchestration** (LangGraph or equivalent state-machine framework) — must implement explicit planning, tool dispatch, observation, and replanning nodes; not a linear chain.
- **MCP** — one custom-built MCP server exposing agent tools (e.g. `query_upcoming_obligations`, `draft_notification`, `schedule_calendar_hold`, `escalate_to_human`); one consumed external MCP server/client integration (e.g. email or calendar).
- **LLM for extraction** (Claude or GPT API) — structured extraction of obligations from contract text into typed schema (obligation type, trigger date, notice window, confidence score).
- **Azure Blob Storage** — source contract PDF storage.
- **Azure Container Apps or Azure Functions** (timer-triggered) — runs the daily autonomous agent loop; this is the "real cloud deployment" requirement, not local-only.
- **Evaluation harness** (reusing my existing RAGAS/LangSmith-style discipline) — golden set with precision/recall/date-accuracy on extraction, *plus* a second layer scoring agent decision quality (false-positive/false-negative escalation rate). This is the part most portfolio projects skip entirely.

---

## 4. Data Sources (already identified — do not re-research)

- **CUAD (Contract Understanding Atticus Dataset)** — 510 real commercial contracts, 13,000+ expert-labeled clauses across 41 categories including Renewal Term, Notice Period, Expiration Date, Termination for Convenience. CC BY 4.0. Available at `github.com/TheAtticusProject/cuad` and on Hugging Face. **Use this as both the ingestion corpus and the golden eval set** (its expert labels serve directly as ground truth).
- **SEC EDGAR Exhibit 10 filings** — real, publicly filed material contracts, for variety beyond CUAD's older contracts.
- **Common Paper** templates (commonpaper.com) — supplementary modern contract templates if more variety in document type is needed.

---

## 5. Scope & Feasibility Constraints (STRICT — build is capped at ≤2 weeks of part-time work)

This must be scoped tightly. Prioritize a small, fully-working, fully-evaluated system over a broad, half-finished one.

**Budget constraint:** the entire build — including all Azure resources — is expected to stay within free-tier / free-credit limits (e.g. Azure Database for PostgreSQL flexible server free tier, Azure Container Apps or Functions consumption free grant, Azure Blob Storage free tier). Do not provision any paid-tier cloud resource without flagging the cost first. LLM API usage should also be kept to a small personal budget.

**In scope:**

- Ingestion pipeline for \~100–150 contracts (bulk from CUAD, \~20–30 from EDGAR for variety)
- Golden eval set of 30–50 contracts sampled from CUAD's existing labels (no new hand-labeling required)
- Postgres schema: contracts, parties, obligations, obligation\_history, agent\_decisions — nothing more elaborate
- One agentic loop: daily scan → decide → act → observe → replan, with a hard retry/budget ceiling
- One custom MCP server with 2–4 tools (not ten)
- One consumed external MCP integration (email OR calendar — pick one, not both)
- A minimal review/approval interface (even a simple CLI or basic web page is acceptable — this is not the differentiator)
- Azure deployment of Postgres + the scheduled agent runner + blob storage
- Eval report: extraction precision/recall/date accuracy + agent escalation false-positive/false-negative rate

**Explicitly OUT of scope (do not build these — scope creep risk):**

- Full-featured UI/dashboard (minimal review screen only)
- Supporting every contract type in existence — pick 3–5 representative types (NDA, MSA, lease, license, supply agreement) and stop
- Multi-tenant/multi-user support
- Fine-tuning any model
- Building more than one custom MCP server
- Real email/calendar provider integration beyond a sandboxed/test account
- Any healthcare or HIPAA-adjacent data handling

**Definition of done:** A scheduled Azure job autonomously scans the obligation store, correctly flags time-sensitive obligations with a measured precision/recall against the CUAD-derived golden set, takes a gated action (draft/send via MCP tool) for high-confidence cases, and escalates low-confidence cases to a human queue — with every decision logged to Postgres for audit/replay.

---

## 6. Request to the Coding Agent

Using the problem statement, technology justification, data sources, and scope constraints above, produce a **phase-by-phase build plan** (5–6 phases, similar in format to a professional project build guide: phase name, goal, concrete tasks, and a "done when" condition per phase). Call out the specific implementation decisions and common failure points at each phase. Keep the full plan buildable within the 2-week scope defined above — if any phase threatens to blow the timeline, flag it and propose a cut rather than silently expanding scope. Note that every technical choice in the project should be defensible and not exists JUST because it had to.
