# Architecture · Viewo Telecom · Agentic Customer Care on Databricks

> Use case: **agentic customer care + revenue assurance** for a quad-play operator (mobile, fibre, TV).
> Company: *Viewo Telecom* (**fictional**, Ireland, ~1.4 M customers) · all data **synthetic** · Azure Databricks (West Europe)
> · Catalog `viewo_care`.

> **State (2026-10-20).** This document reflects what is deployed and evidenced: one Lakeflow pipeline (bronze/silver/gold,
> AUTO CDC, expectations, document AI), Unity Catalog governance, Lakebase (synced tables + app-owned operational schemas +
> Lakehouse Sync), a LangGraph orchestrator with two specialist agents calling MCP tools, hybrid RAG on AI Search, four Unity AI
> Gateway model services (routing v2 driven by a benchmark), MLflow traces in UC with daily evaluation, a Genie agent, an AI/BI
> dashboard, SQL alerts and the Databricks App · all in one Declarative Automation Bundle.

For the step-by-step flow and every table, see **[FLOW_AND_DATA.md](FLOW_AND_DATA.md)**; for each component explained from
scratch, **[FULL_EXPLANATION.md](FULL_EXPLANATION.md)**.

---

## 1. Executive summary

Viewo spends **55 % of its contact-centre cost to serve on two contact reasons** · "why is my bill higher?" and "my
WiFi/broadband doesn't work" (43 % of contacts). Each takes a human 11-12 minutes across CRM, billing, network OSS and manuals;
only 61-69 % are solved first time; 18 % of WiFi/fibre contacts end in a €95 engineer visit. Two hidden problems make it worse:
a **legacy rating code** charging national calls on unlimited plans, and a **router firmware auto-update** (KI-2026-117) that
silently switches off WiFi.

The solution is a **governed multi-agent system on one copy of the data**:

- **Lakeflow** ingests 12 raw feeds (CRM change extracts, CDRs, invoices, PDF bills, router telemetry, manuals, contact
  history), applies data-quality expectations and **reads the PDF bills with citations**.
- **Unity Catalog** governs everything (PII tags, hashed PIN, masks, least-privilege grants, lineage) · including the models,
  the index, the policy functions and the AI's own traces.
- **Lakebase** serves the agents in single-digit ms per lookup (median 7 ms measured) and stores what they *do* (refunds, tickets, reboots, memory), streamed
  back to UC.
- **Agents** (LangGraph orchestrator + Billing + Tech Support) call **MCP tools** and **Unity AI Gateway** model services;
  identity, consent and refund limits are **deterministic code**.
- **Genie** answers the business questions the agents surface (how much do we owe customers, how many routers are affected).
- **The Databricks App** shows the call, the agents' reasoning, the evidence and the governance consoles.

Measured on the deployed app: both issues solved in one 4-turn call (problems → DNI → PIN → consent), first spoken answer in < 5 s, full diagnosis + refund in
23 s, **€0.069 of AI per call**. Business case: **≈ €6.7 M / year** net (conservative €3.4 M), plus **€0.69 M / year** of
over-billing found at source and **~7,700 routers** fixable proactively ([`evidence/history/first_deployment_2026-10-20/business_case.md`](../evidence/history/first_deployment_2026-10-20/business_case.md)).

---

## 2. Design decisions (and why)

The full list · 20 decisions with the rejected alternative and the price paid · is in **[DECISIONS.md](DECISIONS.md)**. The
ones that shape the architecture:

| # | Decision | Why |
|---|---|---|
| D1 | One Lakeflow SDP pipeline for every source | lineage, incremental ingestion, DQ metrics in the event log for free |
| D2 | Document AI **inside** the pipeline (`ai_parse_document` + `ai_extract` with citations) | parse once; bounding boxes make the refund defensible on the customer's own PDF |
| D4 | Raw PII only in bronze; PIN as a salted hash | identity is verified by comparing hashes, so no clear PIN is stored in silver, gold or Lakebase. The PIN the caller says still passes through the intent prompt and that turn's traces |
| D6 | Agents read **Lakebase synced tables**, not the warehouse | ~7 ms (median, measured) vs 1-2 s per lookup; a voice turn makes 11+ lookups |
| D8 | Agents **write** to Lakebase; Lakehouse Sync brings it back to UC | transactional hot path + analytics without pipeline code |
| D11 | Pro-code LangGraph; deterministic nodes for money and equipment | auditable and unit-testable; the LLM never decides identity, consent or refund limits |
| D13/D14 | Unity AI Gateway model services; routing table in git, driven by a benchmark | swap/AB/canary/fallback by config; Opus → Sonnet cut turn 2 from 29.6 s to 23.4 s |
| D15 | MCP server on Databricks Apps for CRM/BSS/OSS | standard, discoverable, owned by the system owner |
| D18 | Everything declarable in one bundle | reproducible, reviewable, grants next to resources |
| D19 | Daily evaluation of **production traces** with calibrated judges | measures what customers experienced; evaluates the evaluator |

---

## 3. Architecture diagram

```mermaid
flowchart TB
  subgraph SRC["Source systems (simulated, synthetic files)"]
    CRM["CRM extracts<br/>CSV UPSERT/DELETE"]; BSS["Billing<br/>CDRs JSON · invoices Parquet · PDF bills"]
    OSS["Network OSS<br/>routers · telemetry · known issues · incidents"]; KB["Knowledge<br/>manual PDF · KB articles"]
    CC["Contact centre history<br/>+ 45-day AI pilot"]
  end
  VOL[("UC volume<br/>viewo_care.raw.landing")]
  SRC --> VOL

  subgraph LF["Lakeflow Spark Declarative Pipeline · viewo-care-lakehouse (serverless)"]
    BR["bronze · 12 Auto Loader streaming tables"]
    SI["silver · AUTO CDC SCD1 · expectations<br/>ai_parse_document + ai_extract (bills, manual)"]
    GS["gold serving · customer_360 · billing_invoices<br/>billing_cdrs · router_status"]
    GA["gold analytics · revenue_assurance_findings · care_baseline<br/>ki117_exposure · ai_pilot_*"]
    KC["gold.kb_chunks (streaming, CDF)"]
    BR --> SI --> GS & GA & KC
  end
  VOL --> BR

  subgraph UC["Unity Catalog · viewo_care"]
    GOV["tags · PIN hash · column mask · grants · lineage"]
    AIS["ai · model services · registries · policy functions · kb_chunks_index"]
    OBS["observability · MLflow traces (Delta) · inference tables · KPI views"]
    OPS["ops · lb_*_history (Lakehouse Sync)"]
  end

  subgraph LB["Lakebase · project viewo-care (Postgres 17)"]
    SV["serving.* synced tables"]; BO["bss_ops.* claims · tickets · remote actions"]; AS["agent_state.* sessions · conversations · steps"]
  end
  GS -->|"synced tables (SNAPSHOT, daily)"| SV
  KC -->|"Delta Sync (TRIGGERED)"| IDX["AI Search · viewo-care-search<br/>kb_chunks_index (HYBRID)"]
  BO & AS -->|Lakehouse Sync| OPS

  subgraph APPS["Databricks Apps"]
    MCP["viewo-bss-oss-mcp<br/>FastMCP · 16 tools"]
    AG["viewo-care-agent<br/>FastAPI + React · LangGraph orchestrator<br/>Billing agent · Tech Support agent"]
  end
  MCP <-->|"reads ~7 ms / writes"| SV & BO
  AG -->|"MCP (tools/list, call_tool)"| MCP
  AG --> AS
  AG -->|HYBRID query| IDX
  AG -->|"OpenAI-compatible API + request tags"| GW["Unity AI Gateway<br/>intent_llm · orchestrator_llm · agent_planner_llm<br/>billing_reasoning_llm · wifi_support_llm<br/>routing · fallbacks · rate limits · policies"]
  GW --> FM["Foundation models<br/>Claude Haiku/Sonnet/Opus · gpt-oss-120b · Llama 4 Maverick · GPT-5.4 mini"]
  GW --> OBS
  AG -->|traces| OBS
  SPEECH["Azure AI Speech<br/>STT en-IE · TTS DragonHD"] <--> UI["Browser · phone + agentic brain"]
  UI <-->|SSE| AG

  GA & OBS & OPS --> GENIE["Genie agent<br/>Care & Revenue Assurance"]
  GA & OBS --> DASH["AI/BI dashboard · SQL alerts"]
  AG -->|Conversation API| GENIE
  OBS --> EVAL["Daily evaluation<br/>judges + code scorers + calibration"]
  EVAL --> AIS

  JOB["Lakeflow Job viewo-care-daily<br/>ingest → refresh serving → evaluate"] -.-> LF & SV & IDX & EVAL
```

---

## 4. Runtime flow of a call

1. **Session** · `POST /api/session` creates `conv-…`, sets the caller ANI, greets, saves the session to Lakebase.
2. **Turn 1** ("my bill is higher… and my WiFi…") · `perceive` (Haiku via `intent_llm`, Jailbreak policy) → 3 intents, negative sentiment,
   no DNI → `authenticate` emits `id_requested` without any CRM lookup (the calling number is never used to identify or name the
   caller) → `compose` asks for the DNI, using no name.
   **DNI turn** ("my DNI is 7 1 2 3 4 2 1 7 C") · the DNI is normalised and checksum-validated in code →
   `crm_identify_by_national_id` (hash lookup in Lakebase) → found `CUST-004217`, first name Alex, **not** verified → `compose`
   greets Alex and asks for the PIN.
3. **PIN turn** ("my PIN is 4 8 1 7") · `crm_verify_identity` → `true` → profile → `discover_agents` (Agent Registry) →
   `dispatch` speaks an interim message at 1.7 s and runs both agents in parallel:
   - Tech Support: router status + incidents + known issues + `kb_search` → `wifi_support_llm` → diagnosis KI-2026-117 and a
     pending `remote_reboot` → **spoken first** at 11.5 s (progressive response);
   - Billing: 3 invoices, lines, CDRs, price changes, tariff (planner + completeness check) → `billing_reasoning_llm`
     (served by Sonnet 5.5) → +€2.53 = €1.98 CPI + €0.55 wrong charge → `check_claim` ALLOW → `bss_create_billing_claim`
     (auto-approved) → PDF highlights.
   - `compose` merges both, asks for consent for the reboot. 23.4 s, €0.063.
4. **Turn 3** ("yes, go ahead") · perception `consent = true` → `execute_action` → `check_consent` ALLOW → reboot → status
   re-read (WiFi green) → ticket resolved. 3.3 s.
5. After every turn: session, steps and conversation KPIs saved to Lakebase (background) → Lakehouse Sync → `ops.lb_*` →
   `observability.live_*`; the MLflow trace lands in `observability.viewo_traces_*`.
6. Next morning: the daily job refreshes data, and **evaluates these traces**.

Detailed node-by-node walk-through: [AGENTS_IN_DEPTH.md §2](AGENTS_IN_DEPTH.md#2-a-turn-node-by-node).

---

## 5. What each Databricks feature covers

| Stage | Need | How it is covered | Code | Evidence |
|---|---|---|---|---|
| **Lakeflow** | Ingest + transform with a declarative pipeline | 12 feeds → bronze (Auto Loader) → silver (AUTO CDC SCD1, 11 expectations, document AI) → gold (serving + analytics + chunks); orchestrated by a Lakeflow Job | `pipelines/transformations/*.sql`, `resources/02_pipeline.yml`, `resources/09_jobs.yml` | [`lakeflow_pipeline.md`](../evidence/history/first_deployment_2026-10-20/lakeflow_pipeline.md), [`job_runs.md`](../evidence/history/first_deployment_2026-10-20/job_runs.md) |
| **Unity Catalog** | Governance of data and AI assets | one catalog, medallion schemas, tags, mask, PIN hash, grants in the bundle; model services, index, policies, traces all in UC | `resources/01_foundation.yml`, `sql/20_governance.sql` | [`governance.md`](../evidence/history/first_deployment_2026-10-20/governance.md) |
| **Lakebase** | Operational serving | 4 synced tables (5.4 ms median), app-owned `bss_ops` + `agent_state`, Lakehouse Sync back to UC | `resources/03_lakebase.yml`, `apps/*/lakebase.py`, `scripts/lakebase_setup.py` | [`lakebase.md`](../evidence/history/first_deployment_2026-10-20/lakebase.md) |
| **ML / GenAI** | Models/agents in production with evaluation | multi-agent LangGraph, MCP, hybrid RAG, gateway routing/fallbacks/policies, benchmark → routing v2, MLflow traces, daily judges + calibration | `apps/care_agent/`, `gateway/`, `notebooks/` | [`e2e_conversation.md`](../evidence/history/first_deployment_2026-10-20/e2e_conversation.md), [`model_benchmark.md`](../evidence/history/first_deployment_2026-10-20/model_benchmark.md), [`evaluation.md`](../evidence/history/first_deployment_2026-10-20/evaluation.md) |
| **Genie agent** | Natural-language analytics | Care & Revenue Assurance space with ×140 instruction; embedded in the app | `genie/care_revenue_assurance.json`, `resources/07_genie.yml` | [`genie_answers.md`](../evidence/history/first_deployment_2026-10-20/genie_answers.md) |
| **Databricks App** | The user-facing experience | voice phone + agentic brain + evidence + AI Factory + Governance + Ask Genie | `apps/care_agent/main.py`, `frontend/` | [`e2e_conversation.md`](../evidence/history/first_deployment_2026-10-20/e2e_conversation.md) |
| **Integrated** | One journey, not stitched demos | the same gold rows feed Lakebase (agents), Genie and the dashboard; what the agents do comes back to UC and is evaluated | everything | [`evidence/README.md`](../evidence/README.md) |
| **Evidence as text** | Runs, not screenshots | every evidence file is pasted query/job/API output | `evidence/` | - |
| **Business case** | Value first | quantified KPIs per owner | `evidence/` | [`business_case.md`](../evidence/history/first_deployment_2026-10-20/business_case.md) |
| **Decisions** | Trade-offs and what was rejected | DECISIONS | `docs/` | - |

---

## 6. What is NOT included (and why)

| Not included | Why | Where it would go |
|---|---|---|
| Real CRM/BSS/OSS integration | no customer systems in the demo; simulated by gold tables + MCP | the same MCP tools calling real APIs; Lakeflow Connect for extracts |
| Telephony (SIP/CCaaS) | browser voice is enough to show the agent loop | contact-centre integration (backlog B8) |
| Incremental synced tables | MV change data feed is Beta / PREVIEW channel | switch `scheduling_policy` when GA (B3) |
| Agents as separate services (A2A over HTTP) | in-process `asyncio` dispatch is simpler and faster for one app | agent cards already in the registry (B4) |
| Real cost from system tables | `system.ai_gateway.usage` × list prices; tokens × price table is used instead | B5 |
| MLflow Prompt Registry | preview not enabled in the workspace; code already prefers it | B6 |
| Human hand-off UI | escalation is recorded (`escalated_l2`, `pending_human_approval`), no agent desktop | pilot scope |
| Semantic long-term memory | a care call needs short-term memory only | - |

---

## 7. Governance, security and privacy

- **Synthetic only**: fictional brand, generated customers (`example.com` emails, fake IBANs), generated PDFs.
- **PII minimisation**: raw PIN / IBAN / date of birth only in bronze (no grants); silver/gold keep a hash, last 4, birth year.
- **Identity**: deterministic, two steps · DNI identifies (hash lookup; no name before it matches), PIN verifies (hash compare)  · 
  mandatory before any account data is spoken; failures are counted.
- **Row-level security for the agents (Lakebase)**: the MCP app's Postgres role cannot read the `serving` tables at all. A correct
  PIN mints a random 30-minute session grant (`agent_api.verify_identity`, stored hashed); every read goes through security-barrier
  views that return only the rows of the customer bound to that grant, and the write tools refuse another customer's invoice or
  router. The grant is attached by the agent runtime in code and never shown to a model or written to a trace; 5 wrong PINs in
  15 minutes lock self-service verification (`lakebase/agent_rls.sql`, D28; probe 13/13 in `evidence/run_2026-10-22/06_row_level_security.md`).
- **Least privilege**: grants and app resources declared in the bundle; each app owns its own Postgres schema; cross-app reads
  through an MCP supervisor tool, not Postgres grants; only the agent app may `EXECUTE` the model services.
- **Secrets**: Azure Speech key in a secret scope, injected as an app resource; the browser gets 10-minute tokens only.
- **Actions**: refunds only with CDR evidence and ≤ €50 without a human (checked in the agent **and** the MCP server); remote
  actions only after explicit consent in the next turn; every action written to Lakebase with the conversation id.
- **Model safety**: gateway service policies (Jailbreak, registered agent), agent guardrails, PII redaction of spoken output,
  prompt rules · and evaluation that checks each rule on real traces.
- **Audit**: MLflow traces as Delta in UC (minimal root inputs: no session object in traces), Lakebase history in UC,
  inference tables per model service, every verification attempt in `agent_api.auth_attempts` (never the PIN).
- **Quality drift**: a daily task compares every judge / code-scorer pass rate, containment and cost per contained contact with its
  baseline and floor (`observability.quality_drift`); an ALERT retriggers the model benchmark, fires a SQL alert and shows on the
  dashboard (D31).
- **Churn model governance**: trained and compared in MLflow, registered in UC (`viewo_care.ai.churn_propensity`), promoted to
  `champion` only through an AUC gate; scores reach the agents through the same row-level-secured path (D29).

---

## 8. Evolution (pilot and beyond)

1. **Pilot (10 weeks, one region)**: connect real CRM/BSS/OSS extracts to the same pipeline; success = containment ≥ 50 %,
   CSAT not lower than today, zero refunds without evidence.
2. **Benchmark at scale**: 177 revenue-assurance customers as ground truth before promoting gpt-oss-120b beyond 20 %.
3. **Proactive campaigns**: fix the legacy rating rule and refund proactively; remote-reboot campaign for KI-2026-117 (Genie
   already sizes both).
4. **Platform**: incremental synced tables, schedule the daily job, production monitors on live traffic, system-table cost,
   Prompt Registry.
5. **Scale-out**: agents as independent services (A2A), more specialists from the registry (a retention agent on top of the
   churn model's loyalty callbacks).

---

## 9. Inventory of deployed components

| Component | Name / id |
|---|---|
| Bundle | `viewo_agentic_care` (target `dev`) |
| Catalog / schemas | `viewo_care` · `raw, bronze, silver, gold, ai, ops, observability, governance` |
| Volumes | `viewo_care.raw.landing`, `viewo_care.raw.artifacts` |
| Pipeline | `viewo-care-lakehouse` · `00000000-0000-4000-8000-000000000009` |
| Jobs | `viewo-care-daily` · `80000000000001` (05:00 Dublin, paused; ingest → churn model → serving refresh → evaluation → quality drift) · `viewo-care-benchmark` · `900000000000002` · `viewo-demo-prepare` · `900000000000011` (re-anchor network data to the demo day) |
| SQL warehouse | `<warehouse-id>` (serverless) |
| Lakebase | project `viewo-care` (PG 17, 0.5-2 CU) · branch `production` · endpoint `primary` · UC catalog `viewo_care_lakebase` |
| Synced tables | `viewo_care_lakebase.serving.{customer_360, billing_invoices, billing_cdrs, router_status, churn_scores}` |
| Row-level security | Postgres schema `agent_api` (views + identity functions, `lakebase/agent_rls.sql`), applied by `scripts/lakebase_setup.py` |
| ML model | `viewo_care.ai.churn_propensity` (UC, alias `champion`) → `viewo_care.ai.churn_scores`, runs in `ai.churn_model_runs` |
| Lakehouse Sync | `sync_bss_ops`, `sync_agent_state` → `viewo_care.ops.lb_*_history` |
| AI Search | endpoint `viewo-care-search` · index `viewo_care.ai.kb_chunks_index` |
| Model services | `viewo_care.ai.{intent_llm, orchestrator_llm, agent_planner_llm, billing_reasoning_llm, wifi_support_llm}` |
| Policy functions | `viewo_care.ai.policy_require_registered_agent`, `viewo_care.ai.policy_block_prompt_extraction` |
| Apps | `viewo-care-agent` (SP `00000000-0000-4000-8000-000000000008`) · `viewo-bss-oss-mcp` (SP `00000000-0000-4000-8000-000000000013`) |
| MLflow experiment | `viewo-care-agents` · `9000000000000001` → `viewo_care.observability.viewo_traces_*` |
| Genie space | `Viewo · Care & Revenue Assurance Genie` · `<genie-space-id>` |
| Dashboard | `Viewo · Agentic Care Outcomes` · `<dashboard-id>` |
| Alerts | `[Viewo] LLM failure-retry rate above 5 percent today`, `[Viewo] Daily AI cost above 1.5x the 14-day average`, `[Viewo] Quality drift: …` (`observability.quality_drift`) |
| Secret | scope `viewo-care`, key `azure-speech-key` |
