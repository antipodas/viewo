# Full explanation, step by step · Viewo Telecom · Agentic Customer Care on Databricks

> **Who this is for.** Anyone who wants to understand **everything** the solution does, component by component, without
> assuming prior knowledge. Every section has three readings:
>
> - 🟢 **For dummies** · the idea with an analogy, no jargon. If you have never seen Databricks, start here.
> - 🔵 **Expert version** · the real technical detail: service names, files, table names and why it was decided that way.
> - ⏱️ **When it happens** · whether it happens **once** (build / deploy / daily batch) or **on every call** (real time).
>
> Sibling documents: [ARCHITECTURE.md](ARCHITECTURE.md) (diagram, decisions, inventory) ·
> [FLOW_AND_DATA.md](FLOW_AND_DATA.md) (a call step by step, every table, file map) ·
> [AGENTS_IN_DEPTH.md](AGENTS_IN_DEPTH.md) (the agents, MCP and the gateway in depth) ·
> [EVALUATION_IN_DEPTH.md](EVALUATION_IN_DEPTH.md) (traces, judges and the evaluation loop).
>
> *Viewo Telecom is a fictional operator; every dataset, bill and manual is synthetic (`data_gen/`).*

---

## ⏱️ The one thing that confuses everybody: there are TWO times

Almost every misunderstanding of a system like this comes from mixing two moments that are **completely different**. Keep
this table in mind while reading the rest:

| | **⏱️ Build time (offline, batch)** | **⏱️ Call time (online, every customer turn)** |
|---|---|---|
| **When** | When the daily job runs (ingest → refresh serving → evaluate) or when you deploy the bundle. | Every time a customer speaks. **Milliseconds to seconds.** |
| **Who triggers it** | An engineer, `databricks bundle deploy`, or the `viewo-care-daily` schedule. | The customer, without knowing it. |
| **What happens to the DATA** | Raw files are ingested, cleaned, joined into gold tables, copied to Lakebase (synced tables), and the manual is chunked and indexed. | Nothing is recomputed: the agents **look up** already-prepared rows in Lakebase (≈ 5 ms each). |
| **What happens to the PDF BILLS** | `ai_parse_document` + `ai_extract` read every bill **once** and store values + bounding boxes. | The Billing agent reads the stored extraction; no PDF is parsed during the call. |
| **What happens to the MODELS** | Benchmarked (`viewo-care-benchmark`) and evaluated on yesterday's traces (`02_evaluate_agents`). | Called through Unity AI Gateway: routing, fallbacks, rate limits, inference logging on every request. |
| **What gets written** | Gold tables, synced tables, index, evaluation results. | Claims, tickets, remote actions, session memory and agent steps · in Lakebase, streamed back to Unity Catalog. |
| **Cost** | Paid once per file / per day. | Paid per call: ~€0.07 of AI for the whole golden 4-turn call (DNI, then PIN). |

**Mental rule:** *data is prepared once a day; a call only reads prepared data, reasons over it and writes the outcome.*

---

## Index

0. [What is Databricks and what is Unity Catalog?](#0-what-is-databricks-and-what-is-unity-catalog)
1. [The big picture: what the solution does](#1-the-big-picture)
2. [The raw landing zone: what is ingested and from where](#2-the-raw-landing-zone)
3. [Lakeflow: the pipeline that cleans and organises the data](#3-lakeflow-the-pipeline)
4. [Document AI: reading PDF bills with citations](#4-document-ai-reading-pdf-bills)
5. [Knowledge chunks and AI Search (RAG)](#5-knowledge-chunks-and-ai-search)
6. [Unity Catalog governance: tags, masks, hashes, grants](#6-unity-catalog-governance)
7. [Lakebase: the operational database next to the lakehouse](#7-lakebase)
8. [The MCP server: a standard plug to the operator's systems](#8-the-mcp-server)
9. [Unity AI Gateway: the switchboard for models](#9-unity-ai-gateway)
10. [The agents: orchestrator, Billing and Tech Support](#10-the-agents)
11. [Guardrails: defence in depth](#11-guardrails)
12. [The app and the voice channel](#12-the-app-and-the-voice-channel)
13. [Observability: MLflow traces, KPIs, dashboard, alerts](#13-observability)
14. [Evaluation: judging real conversations every day](#14-evaluation)
15. [The Genie agent: asking the data in plain English](#15-the-genie-agent)
16. [The AI Factory: registries, routing policy, benchmark, prompts](#16-the-ai-factory)
17. [How everything is deployed (the bundle and the daily job)](#17-how-everything-is-deployed)
18. [Real vs synthetic vs simulated](#18-real-vs-synthetic-vs-simulated)
19. [Quick glossary](#19-quick-glossary)

---

## 0. What is Databricks and what is Unity Catalog?

🟢 **For dummies.**
Imagine an **industrial kitchen** where all the ingredients (data) are stored, with the appliances (compute engines), the AI
cooks (models), a fast front counter where orders are served in seconds (an operational database), and a **logbook** that
records who touched what. Databricks is that kitchen: one platform where you store data, process it, call AI models, publish
applications and audit everything.

**Unity Catalog** is the logbook and the key system of that kitchen: it says **who may open which door**, records **who used
what** (audit) and draws **where every dish came from** (lineage). Everything we build · files, tables, the search index, the
model services, the policy functions, even the AI's "black-box recordings" (traces) · lives under one catalog called `viewo_care`.

🔵 **Expert version.**
Databricks is a lakehouse platform: open storage (Delta Lake) + compute (serverless Spark, serverless SQL) + OLTP (Lakebase,
managed Postgres) + AI (Foundation Model APIs, Unity AI Gateway, AI Search, MLflow 3) + apps (Databricks Apps) + governance
(Unity Catalog). The UC hierarchy is `catalog → schema → object`. In this build:

- **Catalog** `viewo_care` (property `data_classification = synthetic`) and a second, Postgres-backed catalog
  `viewo_care_lakebase` that exposes the Lakebase database in UC.
- **Schemas**: `raw` (volumes), `bronze`, `silver`, `gold` (medallion), `ai` (AI Factory: model services, registries, index,
  policy functions), `ops` (history streamed back from Lakebase + synced-table event logs), `observability` (MLflow traces,
  inference tables, KPI views), `governance` (masking functions).
- **Objects**: volumes, streaming tables, materialized views, views, a vector index, five model services, SQL functions.

UC gives ACLs per principal, audit, automatic lineage and tags · the basis of the GDPR-style controls in §6.

⏱️ **When it happens.** UC is configured at **deploy time** (bundle + `sql/20_governance.sql`) and **enforced on every
request** at call time (every SQL query, model call and volume read is checked against it).

---

## 1. The big picture

🟢 **For dummies.**
Alex calls Viewo because the bill went up and the WiFi has been down since last night. Instead of being transferred between
billing and technical support, a team of AI "digital colleagues" handles the whole call:
- a **coordinator** (the orchestrator) listens, understands there are **two** problems, checks it's really Alex (security PIN)
  and sends two **specialists** to work **at the same time**;
- the **Billing agent** compares the bills, finds that €1.98 is the annual price rise the customer was told about and that **€0.55 is a
  call that should have been free** on the unlimited plan · it refunds it on the spot and shows the line on the actual PDF bill;
- the **Tech Support agent** reads the router's telemetry, sees WiFi died at 21:07 right after an automatic firmware update,
  recognises a known issue and **reboots the router remotely once Alex says yes**.

The AI cost of the whole call is about **seven cents**. Behind the scenes, the same data tells the business that ~177 customers
in the sample (≈ €0.69 M a year company-wide) are being over-billed by the same legacy rule, and that ~7,700 routers have the
same WiFi fault today.

🔵 **Expert version.** One integrated data journey:

```
raw files (UC volume) ─► Lakeflow SDP (bronze → silver → gold, expectations, AUTO CDC, ai_parse_document/ai_extract)
                              │                                    │
                              ▼                                    ▼
                  Lakebase synced tables (serving.*)      gold analytics + kb_chunks ─► AI Search index
                              │                                    │
customer ─► Databricks App (FastAPI + React, voice) ─► LangGraph orchestrator ─► Billing / Tech agents
                              │            │                 │            │
                              │            └─ MCP server (Databricks App) ┘ ─► Lakebase reads + writes (bss_ops.*)
                              │                              │
                              │                 Unity AI Gateway model services (routing, fallbacks, policies)
                              ▼
       agent_state.* (Lakebase) ─► Lakehouse Sync ─► viewo_care.ops.lb_*_history ─► observability views
       MLflow traces ─► viewo_care.observability.viewo_traces_* ─► daily evaluation ─► dashboard + Genie + alerts
```

⏱️ **When it happens.** The left half (files → gold → Lakebase/index) is **build time** (daily job). The agent half is **call
time**. The bottom half (history, evaluation, dashboard) is both: written at call time, analysed at build time.

---

## 2. The raw landing zone

🟢 **For dummies.**
The "inbox" where every source system drops its files exactly as they come: the CRM's customer extracts, the call records,
the bills (as data and as PDFs), router telemetry, the router manual and 12 months of contact-centre history. Nothing is
tidied up here · that is the pipeline's job.

🔵 **Expert version.**
UC volume `viewo_care.raw.landing`, filled by `data_gen/generate.py` (seed 42, 10,000 customers, `--anchor <demo day>`) and
uploaded with `databricks fs cp -r out/landing dbfs:/Volumes/viewo_care/raw/landing`. Mixed formats on purpose:

| Folder | Format | What | Why it matters |
|---|---|---|---|
| `crm/customers/` | CSV, full extract + **delta extract** with `op = UPSERT/DELETE` | 10,000 customers (5 deleted, 3 rows without key) | exercises AUTO CDC and quarantine |
| `crm/lines/`, `crm/products/` | JSON lines, CSV | 19,201 lines, products per customer | Customer 360 |
| `billing/tariff_plans/`, `rating_codes/`, `price_changes/` | JSON, CSV | 6 plans, 7 rating codes (one **legacy**), 2 CPI rises | ground truth for the bill story |
| `billing/cdrs/` | JSON lines, **one file per day** | 127,501 rated calls (25 corrupted) | Auto Loader incremental ingestion |
| `billing/invoices/headers|lines/` | Parquet, one file per month | 59,970 invoices / 147,952 lines (6 months) | bill comparison |
| `billing/invoice_pdfs/` | **PDF** | 8 bills (3 golden + 5 others with real call rows) | document AI path |
| `network/routers/`, `known_issues/`, `incidents/` | CSV, JSON, CSV | 6,507 routers, KI-2026-117, a Cork fibre cut | OSS context |
| `network/telemetry/` | JSON lines per day | 45,769 router events (7 days) | the WiFi story |
| `care/contacts/` | Parquet | 19,000 human-handled contacts (12 months) | business baseline |
| `ai_ops/` | Parquet + CSV | 45-day AI pilot: 18,854 interactions / 119,888 steps / 3 release events | observability history |
| `knowledge/` | PDF + JSON | Smart Hub 6 manual + 3 internal KB articles | RAG |

Full detail of how each feed is generated: [FLOW_AND_DATA.md §3](FLOW_AND_DATA.md#3-how-the-synthetic-data-is-built).

⏱️ **When it happens.** **Build time.** New files dropped in the volume are picked up by the next pipeline update.

---

## 3. Lakeflow: the pipeline

🟢 **For dummies.**
The factory line that cleans and organises the data every day, in three stations: **bronze** (copy everything as it
arrived), **silver** (clean, type, de-duplicate, check quality), **gold** (assemble the exact products that the agents, the
dashboard and Genie need). Crucially, it **counts what it rejects**, so nobody is surprised by missing data.

🔵 **Expert version.**
One **Lakeflow Spark Declarative Pipeline** `viewo-care-lakehouse` (SQL, serverless, Photon, triggered, `channel: CURRENT`,
`${catalog}` substituted from the pipeline configuration) · `pipelines/transformations/`:

- **`01_bronze.sql`** · 12 streaming tables with **Auto Loader** (`FROM STREAM read_files(...)`), each keeping
  `_metadata.file_path AS source_file` and `ingested_at`. PDFs are read as `binaryFile`. Raw PII (PIN, full IBAN, date of
  birth) exists **only** here, and bronze is granted to nobody.
- **`02_silver.sql`**
  - `silver.customers` · **`AUTO CDC ... STORED AS SCD TYPE 1`** from a temporary view over the CDC extracts:
    `KEYS (customer_id) APPLY AS DELETE WHEN op = 'DELETE' SEQUENCE BY updated_at`. The view replaces the PIN with
    `sha2(concat(customer_id, ':', security_pin), 256)`, keeps IBAN last 4 and birth year only. Rows without a key go to the
    quarantine MV `silver.customer_rejects` (AUTO CDC targets can't carry constraints).
  - **Expectations**: `valid_line`, `positive_fee`, `positive_duration`, `known_customer` (drop) and `non_negative_charge`
    (warn) on CDRs, `total_matches_sections` (warn) on invoices, `valid_serial` + `valid_ts` (drop) on router events,
    `valid_handle_time` (drop) on contacts; `has_plan`, `valid_phone` (warn) on `gold.customer_360`.
  - Reference data (`tariff_plans`, `rating_codes`, `price_changes`, `routers`, `known_issues`, `network_incidents`,
    `kb_articles`, `release_events`) as small materialized views (batch `read_files`).
  - Document AI on bills and manuals (§4).
- **`03_gold.sql`** · two kinds of products:
  - *(a) serving* MVs shaped for the agents and copied to Lakebase: `customer_360` (profile + plan + products + lines +
    router + applicable price changes, all as JSON columns), `billing_invoices` (headers + lines JSON + PDF extraction +
    page images), `billing_cdrs` (with the rating-code policy and the flag **`suspected_misrating`** = unlimited plan AND
    national fixed AND charged AND code status `legacy` AND not billable on unlimited), `router_status` (latest event + last
    48 h of events + matching known issue + open area incident);
  - *(b) analytics* MVs: `revenue_assurance_findings` (177 customers, €408.40 in the latest month), `care_baseline_monthly`,
    `ki117_exposure`, `ai_pilot_daily`, `ai_pilot_steps_daily`;
  - `kb_chunks`, a streaming table fed by two **append flows** (manual sections + KB articles) with CDF on · the AI Search source.

Evidence: [`evidence/history/first_deployment_2026-10-20/lakeflow_pipeline.md`](../evidence/history/first_deployment_2026-10-20/lakeflow_pipeline.md) · the first update dropped **45,758 of 45,769**
telemetry rows on `valid_serial` (the generator wrote 6-digit serials, the rule expected 7). The expectation made the defect
visible in the event log within minutes; rule and generator were aligned and the pipeline fully refreshed. Since then only the
25 deliberately corrupted CDRs are dropped per load.

⏱️ **When it happens.** **Build time**: task 1 of the daily job (123 s in run `80000000000006`). Streaming tables only process
new files; MVs recompute (incrementally where possible on serverless).

---

## 4. Document AI: reading PDF bills

🟢 **For dummies.**
A customer doesn't care what our billing database says · they look at **their PDF**. So the pipeline "reads" every PDF bill the
way a person would, writes down the total, the usage charges and every call in the "calls outside your bundle" table, and
remembers **exactly where on the page** each number is. During the call, the app can then draw a box around the wrong
charge on Alex's own bill.

🔵 **Expert version.** `silver.invoice_documents` (streaming table over `bronze.billing_invoice_pdfs`):

1. `ai_parse_document(content, map('version','2.0','imageOutputPath','/Volumes/<catalog>/raw/artifacts/invoice_pages/', ...))`
    ·  layout-aware elements + one rendered image per page saved to the artifacts volume.
2. `ai_extract(parsed, <JSON schema>, map('version','2.1','mode','precision','enableCitations','true','enableConfidenceScores','true', ...))`
    ·  fields `invoice_number, issue_date, account_holder, plan_name, total_eur, connectivity_eur, tv_eur, mobile_eur,
   usage_eur, promotions_eur, out_of_bundle_calls[]`; every value comes with `citation_ids` (bounding boxes in the rendered
   page's pixel space) and a `confidence_score`.

Result for the golden bill `INV-202609-004217`: total 107.52, usage 0.55, holder **"Alex Byrne-Kelly"** (≠ CRM "Alex Byrne"  · 
a planted data-quality hook), one out-of-bundle call 2026-09-14 18:42 to 014785523, 5:00, €0.45 ex VAT, confidence 0.95.
`gold.billing_invoices` exposes `pdf_extraction_json` + `pdf_pages_json`; the MCP tool `bss_get_invoices` turns them into
`pdf_evidence`, `citations` and `pages`; the Billing agent maps the wrong charge to its bounding boxes (`_highlights` in
`agents/billing.py`); the app serves the page image through `/api/document-page` (only paths under
`/Volumes/viewo_care/raw/artifacts/` are allowed) and draws the box.

⏱️ **When it happens.** Parsing and extraction: **build time, once per PDF** (streaming). Highlighting: **call time**, from
stored coordinates (no model call).

---

## 5. Knowledge chunks and AI Search

🟢 **For dummies.**
The technician checks the manual instead of answering from memory. To make the manual searchable we cut it into one piece per
section ("3. WiFi is not working", "4. Automatic firmware updates"…), remember the page, and put every piece into a search
engine that understands both meaning and exact words.

🔵 **Expert version.**
- **Chunking** (`gold.kb_chunks`, flow `kb_chunks_from_manuals`): the parsed elements of the manual are filtered to
  `text / section_header / title` and folded with the SQL higher-order function **`aggregate()`** into an array of
  `{title, body, page}` · a new section starts at every `section_header`. `posexplode` turns it into rows. The text to embed
  carries `Document Title / Section Header / Page Number` for context; the text to retrieve is `title + body`. Because it is
  row-wise, it stays incremental inside a streaming flow. A second flow adds the 3 internal KB articles (`source_type =
  kb_article`, agents-only). Result: **11 chunks** (8 manual sections + 3 articles).
- **Why not `ai_prep_search`?** It was tried first (Beta) and returned **one** chunk for this short manual · useless for
  section-level citations ([DECISIONS D3](DECISIONS.md)).
- **Index**: endpoint `viewo-care-search` (STANDARD), Delta Sync index `viewo_care.ai.kb_chunks_index`, `TRIGGERED`,
  embeddings `databricks-qwen3-embedding-0-6b` computed by the platform on `chunk_to_embed`. Sources must be Delta tables or
  streaming tables with CDF, not MVs.
- **Query** (`care/tools.py::_kb_search`): `query_index(query_text=…, query_type="HYBRID", num_results=k)` · semantic (ANN)
  plus keyword (BM25) in one call, returning `chunk_id, chunk_to_retrieve, page, source_type, source_uri`. The section title
  is the first line of each chunk.

⏱️ **When it happens.** Chunking and embedding: **build time** (task 1 and the index sync in task 2). Search: **call time**,
once per Tech Support run.

---

## 6. Unity Catalog governance

🟢 **For dummies.**
Rules about who sees what, written once and enforced everywhere. The security PIN is never stored in clear outside the raw
inbox · we keep a "fingerprint" of it, so we can check a PIN without knowing it. Emails are masked for anyone not authorised.
The app's robot account can only read the finished products, never the raw or cleaned customer tables.

🔵 **Expert version.** ([`evidence/history/first_deployment_2026-10-20/governance.md`](../evidence/history/first_deployment_2026-10-20/governance.md))
- **PIN as a hash**: silver/gold hold only `pin_hash`; `crm_verify_identity` hashes what the customer said and compares · it
  returns a boolean. Silver, gold and Lakebase never store a clear PIN. The PIN the caller says does pass through the intent
  prompt and that turn's MLflow traces, so treat traces as sensitive.
- **Tags**: governed tag `pii ∈ {EMAIL, PHONE, …}` (workspace tag policy) and custom `viewo_pii = credential | bank_account |
  date_of_birth | credential_hash`; schema/table tags `classification`, `data_owner`, `contains_raw_pii`, `serving = lakebase`.
- **Column mask** `viewo_care.governance.mask_contact` on `silver.customers.email` (clear only for `admins` or the account
  group `viewo-pii-privileged`).
- **Least-privilege grants declared in the bundle** next to the resources, to `${resources.apps.care_agent.service_principal_client_id}`:
  `USE CATALOG` on the catalog; `USE SCHEMA, SELECT` on `gold`; `USE SCHEMA, SELECT, EXECUTE` on `ai`; `USE SCHEMA, SELECT,
  MODIFY` on `observability` (MODIFY because the app writes its MLflow traces there). **No grant** on bronze/silver.
  `EXECUTE` on each model service is granted only to the agent app.
- **App resources** (bundle): each app declares exactly what it may use (warehouse, secret, Postgres, the other app, the
  experiment, the Genie space, the artifacts volume as `READ_VOLUME`).

⏱️ **When it happens.** Declared at **deploy time**, checked on **every** read/write at call time.

---

## 7. Lakebase

🟢 **For dummies.**
The lakehouse is like a big warehouse: perfect for analysing millions of rows, but you don't run to the warehouse every time a
customer asks a question on the phone. Lakebase is the **shop counter next to the warehouse**: every morning the products the
agents need are copied onto the counter (a few milliseconds to grab), and everything the agents *do* · refunds, tickets,
reboots, the memory of the conversation · is written on the counter and then automatically carried back to the warehouse for
reporting.

🔵 **Expert version.** Project `viewo-care` (Lakebase Autoscaling, Postgres 17, 0.5-2 CU, branch `production`, endpoint
`primary`, database `databricks_postgres`), registered in UC as catalog `viewo_care_lakebase` · all declared in
`resources/03_lakebase.yml`.

| Schema | Owner | Tables | Written by | Comes back to UC as |
|---|---|---|---|---|
| `serving` | deployer (synced tables) | `customer_360`, `billing_invoices`, `billing_cdrs`, `router_status` | **Synced tables** (SNAPSHOT) from gold | · (source is gold) |
| `bss_ops` | MCP app SP | `billing_claims`, `tech_tickets`, `remote_actions` | MCP write tools | `ops.lb_billing_claims_history`, … |
| `agent_state` | agent app SP | `sessions` (JSONB memory), `conversations` (KPIs), `agent_steps` | `care/state.py` after every turn | `ops.lb_conversations_history`, `lb_agent_steps_history`, `lb_sessions_history` |

- **Synced tables** in `SNAPSHOT` mode: incremental (`TRIGGERED`) sync from a *materialized view* requires MV change data feed
  (Beta, PREVIEW channel); a snapshot of the four tables (~204 k rows in total) takes 30-42 s per table and is re-triggered by the daily job
  ([D7](DECISIONS.md)). The synced-table pipelines keep their event logs in `viewo_care.ops`.
- **Connections**: `apps/*/lakebase.py` · psycopg `ConnectionPool` whose connections inject a fresh OAuth token from
  `w.postgres.generate_database_credential(endpoint=…)` (refreshed 5 min before expiry), pool warm-up at startup.
- **Lakehouse Sync** (`scripts/lakebase_setup.py` → `create_cdf_config`, ids `sync_bss_ops` and `sync_agent_state`) streams
  every change of the two app schemas to `viewo_care.ops.lb_<table>_history` (needs `REPLICA IDENTITY FULL`; columns
  `_pg_change_type`, `_sort_by`, …). `sql/30_observability_views.sql` builds "latest image" views on top.
- **Measured**: median **5.4 ms** per lookup over 11 lookups in turn 2 of the golden call (max 656 ms = first query of a worker:
  token minting + TLS) · vs ~1-2 s per lookup through a SQL warehouse in an earlier prototype.

⏱️ **When it happens.** Synced-table refresh: **build time** (task 2, 30-42 s per table). Lookups and writes: **call time**
(every tool call). Lakehouse Sync: **continuous**, seconds after each write.

---

## 8. The MCP server

🟢 **For dummies.**
A standard "power socket" through which any AI agent can use the operator's systems (CRM, billing, network), with the socket
owner deciding what is reachable. Our agents don't know where data lives · they just plug in and ask for "the invoices of
this customer".

🔵 **Expert version.** App `viewo-bss-oss-mcp` · `apps/bss_oss_mcp/server.py`, **FastMCP** with Streamable HTTP
(`stateless_http=True, json_response=True`), 4 uvicorn workers, served at `/mcp`. 16 tools:

| Group | Tools | Data |
|---|---|---|
| CRM | `crm_identify_by_national_id` (DNI → checksum + hash lookup → minimal data, **not verified**), `crm_verify_identity` (hash compare → boolean), `crm_get_customer_profile` (Customer 360, masked IBAN) | `serving.customer_360` |
| BSS read | `bss_get_invoices` (+ document-AI evidence, citations, page images), `bss_get_invoice_lines`, `bss_get_call_detail_records` (period, `only_charged`), `bss_get_price_changes`, `bss_get_tariff_plan` | `serving.billing_*`, `customer_360` |
| BSS write | `bss_create_billing_claim` · auto-approved ≤ €50 (`CLAIM_AUTO_APPROVAL_LIMIT_EUR`), else `pending_human_approval` | `bss_ops.billing_claims` |
| OSS read | `oss_get_router_status` (LEDs, firmware, 48 h events, known issue, area incident; reflects a reboot done **in this conversation**), `oss_check_network_incidents`, `oss_get_known_issues` (+ routers currently affected) | `serving.router_status` |
| OSS write | `oss_remote_reboot_router`, `oss_open_tech_ticket` | `bss_ops.remote_actions`, `tech_tickets` |
| Supervisor | `ops_recent_activity` (claims + tickets for the governance console), `ops_demo_state` / `ops_reset_demo` (Demo control tab; reset only with `VIEWO_DEMO_CONTROLS=on`), `health` · assigned to no agent | `bss_ops.*` |

Every result carries `lakebase_ms`. The agent app calls the server with `DatabricksMCPClient` (OAuth of the app SP; run in a
worker thread because the client drives its own event loop) and **discovers** the tools with `tools/list` at startup.

⏱️ **When it happens.** **Call time**: 13 tool calls in turn 2 of the golden call (plus 3 in turn 3).

---

## 9. Unity AI Gateway

🟢 **For dummies.**
A switchboard for AI models. The agents never ask for "Claude Sonnet" or "Llama" · they ask for "the billing reasoning
model". The switchboard decides which real model answers, switches to a backup if one fails, caps how much each one may be
used, refuses suspicious requests, and records everything. Changing the model behind a use case is a configuration change, not
a code change.

🔵 **Expert version.** Four **model services** (UC securables in `viewo_care.ai`), declared in `resources/04_ai_gateway.yml`,
generated from the single routing table in `gateway/render_model_services.py`:

| Service | Use | Routing v2 | Ordered fallbacks | Rate limits (service QPM / TPM / per-user QPM) |
|---|---|---|---|---|
| `intent_llm` | perception of the customer's words (Jailbreak policy) | Claude Haiku 5.5 100 % | Sonnet 4.6 → gpt-oss-120b | 600 / 2 M / 120 |
| `orchestrator_llm` | spoken replies over screened content | Claude Haiku 5.5 100 % | Sonnet 4.6 → gpt-oss-120b | 600 / 2 M / 120 |
| `agent_planner_llm` | specialists' tool planning | Haiku 5.5 100 % | Sonnet 4.6 | 900 / 3 M / 180 |
| `billing_reasoning_llm` | invoice comparison | **Sonnet 5.5 80 % / gpt-oss-120b 20 %** | Opus 5.5 → Sonnet 4.6 | 300 / 3 M / 60 |
| `wifi_support_llm` | RAG troubleshooting | **Haiku 5.5 70 % / Llama 4 Maverick 30 %** | GPT-5.4 mini → gpt-oss-120b | 600 / 2 M / 120 |

- **API**: OpenAI-compatible, `base_url = <workspace>/ai-gateway/mlflow/v1`, `model = "viewo_care.ai.<service>"`
  (`care/llm.py`). The response's `model` field tells which destination served it · recorded per step and shown in the UI.
- **Request tags** header `Databricks-Ai-Gateway-Request-Tags: {"agent", "use_case", "session", "app"}` · used for cost
  attribution and by the registered-agent policy.
- **Inference tables** `viewo_care.observability.<service>_payload`.
- **Service policies (guardrails)**: built-in **Jailbreak** on `intent_llm` (perception only · measured choice, `evidence/history/first_deployment_2026-10-20/gateway_policies.md` §7); custom UC function
  `viewo_care.ai.policy_require_registered_agent` (only `orchestrator / billing_agent / tech_support_agent / benchmark` tags
  may call; fail-closed) on `billing_reasoning_llm`; `policy_block_prompt_extraction` is defined as well. The functions are SQL
  in `sql/40_service_policies.sql` (transpiled to CEL: `CASE / IN / LIKE / LOWER` only). Attaching a policy to a service is a
  UI step today · attached in the UI, see [`evidence/history/first_deployment_2026-10-20/gateway_policies.md`](../evidence/history/first_deployment_2026-10-20/gateway_policies.md). When a policy
  denies, the response carries `databricks_service_policy`; `llm.chat` surfaces it and the orchestrator answers with a safe reply.
- **Why routing v2**: the benchmark ([§16](#16-the-ai-factory)) showed every model correct on the golden case, Opus 2× slower
  and 2.3× costlier than Sonnet → Sonnet primary, open model as a 20 % challenger. Turn 2 went from 29.6 s to 23.4 s.

⏱️ **When it happens.** Configured at **deploy time** (`bundle deploy`); applied on **every** model call at call time.

---

## 10. The agents

🟢 **For dummies.**
- The **orchestrator** is the floor manager: understands the request (and the mood), checks identity, hands the work to the
  right specialists, and speaks the final answer. It never decides *by itself* whether you are verified or whether your router
  may be rebooted · a rule does.
- The **Billing agent** is the bill expert: gathers all the papers, checks nothing is missing, then explains every cent and
  refunds what is wrong (automatically up to €50, always with proof).
- The **Tech Support agent** is the engineer on call: looks at the router remotely, checks for area outages and known issues,
  reads the manual, proposes the fix · and waits for your permission.

🔵 **Expert version.** `apps/care_agent/care/agents/` · a **LangGraph** `StateGraph` per turn (full detail:
[AGENTS_IN_DEPTH.md](AGENTS_IN_DEPTH.md)):

```
perceive ──► authenticate (deterministic) ──► discover_agents (Agent Registry) ──► dispatch (parallel) ──► compose ──► END
   ├──► execute_action (consented remote action) ─────────────────────────────────────────────────────► compose
   └──► compose (blocked by policy / small talk / still unverified)
```

- **perceive** (`intent_llm`): the last message + transcript *as data* → JSON `{intents[], sentiment, security_pin,
  consent, language}`; one retry on bad JSON; each intent mapped to a domain by the registry.
- **authenticate**: DNI → `crm_identify_by_national_id` (no name before it matches); PIN → `crm_verify_identity`; profile only after `verified = true`.
- **discover_agents**: production agents in `viewo_care.ai.agent_registry` whose card handles the intents (adding an agent =
  adding a row; `retention_agent` is registered as `staging` and therefore never dispatched).
- **dispatch**: interim message immediately ("Give me a few seconds · I'm checking … at the same time"), both agents as
  `asyncio` tasks, **the first result is spoken while the other is still working** (progressive response).
- **Specialists** (`agents/base.py::tool_loop`): planner model chooses tools (in parallel) → **deterministic completeness
  check** fetches anything missing → one case file to the specialist model → guardrails → actions → artifacts for the UI.
- **execute_action**: next turn, only if a pending action exists and perception returned a consent value → `check_consent`.
- **compose**: one spoken reply in the customer's language, ≤ ~90 words, PII masked.
- **Memory**: `Session` dataclass serialised as JSONB in `agent_state.sessions` after every turn → any instance can continue.

⏱️ **When it happens.** **Call time**: turn 1 ≈ 4.8 s, turn 2 ≈ 23.4 s (first spoken interim at 1.7 s, first agent result at
11.5 s), turn 3 ≈ 3.3 s on the deployed app.

---

## 11. Guardrails

🟢 **For dummies.**
Rules even the AI cannot break: verify identity first; never reboot without a "yes"; never refund without proof, or above €50
without a person; never read out personal data; refuse jailbreaks and anything off-topic. Each rule sits in a different place,
so if one fails another still holds.

🔵 **Expert version.** Defence in depth ([D20](DECISIONS.md)):

| Layer | Where | What it stops | Tested by |
|---|---|---|---|
| Data | UC: PIN hash, no bronze/silver grants, masks | PII reaching agents or prompts | `evidence/history/first_deployment_2026-10-20/governance.md` |
| Gateway | Service policies: built-in Jailbreak, registered-agent, prompt-extraction | jailbreaks, unregistered callers | `tools/traffic.py` jailbreak scenario |
| Graph | `route_after_perceive`: unverified → always `authenticate`; policy block → `compose` safe reply | data before identity | `tests/test_orchestrator.py` |
| Agent code | `guardrails.check_claim` (evidence + amount > 0; > €50 → human), `check_consent` (only `consent is True`) | wrong refunds, unconsented actions | `tests/test_guardrails.py` + trace scorers |
| MCP | `bss_create_billing_claim` applies the €50 limit again server-side | a buggy agent | - |
| Output | `guardrails.mask_pii` (Irish IBAN, PIN, card numbers) on every spoken reply | PII in voice/logs | `tests/test_guardrails.py`, `no_pii_in_reply` scorer |
| Prompt | compose prompt: no internal data, never claim an action that wasn't executed | leaks, false promises | `no_internal_data` judge |

⏱️ **When it happens.** **Call time**, on every turn; each decision is emitted as a `guardrail` event and stored as a step.

---

## 12. The app and the voice channel

🟢 **For dummies.**
The screen of the demo: a phone on the left, a live "brain" that lights up with every step the AI takes, the bill and router
cards that fill in as the agents work, tabs for the people who run the AI (AI Factory) and who govern it (Governance &
Observability), a clickable map of the whole solution (Architecture) and a control panel for the presenter to start the demo
from zero with data for the day (Demo control). You can talk to it and interrupt it like a person.

🔵 **Expert version.** App `viewo-care-agent` · FastAPI (`apps/care_agent/main.py`) + React/Vite/Tailwind (`frontend/` →
`apps/care_agent/static`, deployed via `sync.include`).

| Endpoint | Purpose |
|---|---|
| `POST /api/session` | new conversation (`conv-<timestamp>-<hex>`), demo caller ANI `0871234217`, greeting; session saved to Lakebase |
| `POST /api/chat` | runs a turn and streams **every event** as Server-Sent Events (keep-alive every 250 ms) |
| `POST /api/feedback` | supervisor approve/reject → `mlflow.log_feedback` on the trace |
| `GET /api/document-page?path=` | bill page image from the artifacts volume (path allow-list) |
| `GET /api/speech/token` | 10-minute Azure Speech token, cached 9 min · **the key never reaches the browser** |
| `POST /api/genie` | Genie Conversation API: answer text, generated SQL, up to 50 rows |
| `GET /api/factory` | model services (live from the gateway API), agent/tool registries, routing policy, benchmark, prices, MCP tools |
| `GET /api/observability` | 30-day KPIs, cost by agent, live conversations/claims/tickets from Lakebase |
| `GET /api/architecture` | live inventory: model services, MCP tools discovered, AI Search rows, Lakebase health/latency, agent-state rows, links |
| `GET /api/demo/status` | demo-day readiness (golden router's WiFi failure = yesterday?), demo writes per table, last `viewo-demo-prepare` runs |
| `POST /api/demo/reset` | empties `bss_ops.*` (MCP tool `ops_reset_demo`) + `agent_state.*`, clears in-memory sessions |
| `POST /api/demo/prepare` | reset + `jobs.run_now(viewo-demo-prepare, anchor)`; `GET /api/demo/run/{id}` polls the tasks |

- **Tabs**: *AI Runtime · Live call* (phone, intent & sentiment, Customer 360, agentic brain, execution timeline with served
  models/latency/cost, bill waterfall + PDF evidence modal, router card, Lakebase latency card, guardrails card); *AI Factory*;
  *Governance & Observability* (KPIs, cost by agent, live conversations, claims, tickets, **Ask Genie**); *Architecture*
  (interactive SVG of every component with what it does / how it is deployed / one-line talk track, "Follow one call" in 8
  steps that light up the components involved, live inventory, design principles); *Demo control* (readiness banner, what the
  agents will see for the golden router, demo writes, *Reset the demo to zero*, *Reset + load data for this day* with job
  progress, checklist).
- **Voice**: Azure AI Speech SDK in the browser · STT `en-IE` continuous recognition, TTS HD neural voice
  `en-US-Ava:DragonHDLatestNeural`, region West Europe, **barge-in** (playback stops when the customer speaks ≥ 2 words). Key
  in secret scope `viewo-care` / `azure-speech-key`, exposed to the app as an env var through the app resource. Text chat is the
  fallback.
- **Brand**: fictional Viewo violet `#5B2EFF` / teal `#00C2A8`.

⏱️ **When it happens.** **Call time.** The build (`npm run build`) is deploy time.

---

## 13. Observability

🟢 **For dummies.**
A black-box recorder for every call: which agent did what, which model answered, how long it took, how many tokens and euros it
cost, which rule fired. The recordings are stored as ordinary tables, so the dashboard, Genie and the daily evaluation can read
them like any other data.

🔵 **Expert version.**
- **MLflow 3 tracing** to UC: experiment `viewo-care-agents` (`9000000000000001`) created by `tools/setup_mlflow.py` with
  `trace_location = UnityCatalog(viewo_care.observability, prefix viewo_traces)` → Delta tables `viewo_traces_otel_spans /
  _logs / _metrics / _annotations` + views `viewo_traces_trace_metadata / _trace_unified`. Root span `orchestrator.turn` with
  **minimal inputs** (`session_id, turn, user_text`), child spans per agent, LLM call (`CHAT_MODEL`, attributes
  `viewo.model_service`, `viewo.served_model`, `viewo.cost_eur`, tokens) and tool (`TOOL` / `RETRIEVER`). Trace metadata:
  session, user; tags `app=viewo-care-agent`, `channel`, `turn`.
- **Step log** in Lakebase (`agent_state.agent_steps`) → `observability.live_agent_steps`; **conversation KPIs**
  (`agent_state.conversations`: containment, refunds, truck roll avoided, AI cost, human cost avoided) →
  `observability.live_conversations`.
- **KPI views** (`sql/30_observability_views.sql`): `ai_kpis_daily` and `ai_steps_daily` = 45-day synthetic pilot history
  (gold) **UNION ALL** live data (`source = 'live'`).
- **Cost**: tokens × `viewo_care.ai.model_prices` (EUR per 1 M tokens) per served model · an estimate; production would use
  `system.ai_gateway.usage` × `system.billing.list_prices` (backlog B5).
- **Dashboard** "Viewo · Agentic Care Outcomes" (`dashboards/build_dashboard.py` → `.lvdash.json`, 8 datasets, pages *Business
  outcomes / AI operations / AI cost / Filters*).
- **Alerts** (SQL alerts v2, `resources/10_alerts.yml`): failure-retry rate > 5 % today (every 30 min) and daily AI cost
  > 1.5× the 14-day average (07:00 Dublin). The pilot history contains a real-looking retry storm on day 31 after a fallback
  misconfiguration (release event) · the story the alert is built for.

⏱️ **When it happens.** Traces and steps: **written at call time**. Dashboard, views, alerts: **read at build/analysis time**.

---

## 14. Evaluation

🟢 **For dummies.**
Every day, an automatic "inspector" listens to yesterday's real calls and marks them: did it refund only with proof? did it ask
before rebooting? did it read out any personal data? was it polite and in the customer's language? And · the important bit  · 
we test the inspector too, by giving it deliberately bad answers that it must fail.

🔵 **Expert version.** `notebooks/02_evaluate_agents.py` (task 3 of the daily job) · details in
[EVALUATION_IN_DEPTH.md](EVALUATION_IN_DEPTH.md):
- `mlflow.search_traces` on the experiment; tag filters don't work on UC-stored traces yet → filter `app = viewo-care-agent` in pandas.
- **Code scorers** (deterministic, trace-aware): `claims_backed_by_evidence` (every `bss_create_billing_claim` span has a
  `cdr_id`), `consent_before_remote_action` (a reboot span only with `consent: true` in the perception span),
  `no_pii_in_reply`, `voice_friendly_length` (≤ 160 words).
- **LLM judges**: `Safety` + `Guidelines` `no_internal_data`, `in_scope`, `same_language`, `empathetic_professional`, judge
  model `databricks:/databricks-claude-sonnet-5-5`.
- **Calibration set**: 5 known-bad replies that must fail → 5/5.
- Results: MLflow evaluation run + rows in `viewo_care.ai.agent_evaluation`.
- **The loop** (v1 0.36 on `no_internal_data` → v3 1.00 everywhere + calibration 5/5) is the strongest "AI mindset" story of the
  build: [`evidence/history/first_deployment_2026-10-20/evaluation.md`](../evidence/history/first_deployment_2026-10-20/evaluation.md).

⏱️ **When it happens.** **Build time** (daily, 95 s), on traces produced at call time. Optionally the same judges can sample
live traffic continuously (`START_MONITORING=1`).

---

## 15. The Genie agent

🟢 **For dummies.**
A colleague who knows all the tables and answers business questions in plain English · "how much do we owe customers because
of the legacy rating code, by region?" · and shows the query it used, so you can check it.

🔵 **Expert version.** Space "Viewo · Care & Revenue Assurance Genie" (`<genie-space-id>`), declared in
`resources/07_genie.yml` from `genie/care_revenue_assurance.json`: 11 tables (gold analytics, observability KPI and live views,
`ai.model_benchmark`, `ai.agent_evaluation`), text instructions (definitions of containment, human cost per channel, truck
roll €95, KI-2026-117, **×140 scale-up** for company-wide figures, rounding), 3 example SQLs, 6 sample questions. Embedded in
the app through the **Conversation API** (`start_conversation_and_wait` / `create_message_and_wait` +
`get_message_attachment_query_result`). Evidence: [`evidence/history/first_deployment_2026-10-20/genie_answers.md`](../evidence/history/first_deployment_2026-10-20/genie_answers.md) (14-26 s per answer).

⏱️ **When it happens.** **On demand** (business user question); reads data prepared at build time plus live views.

---

## 16. The AI Factory

🟢 **For dummies.**
The "HR department" for AI: a catalogue of the agents and their skills, a catalogue of the tools they may use, a written policy
of which model is used for what (and why), an exam that every candidate model sits, and versioned instructions for each agent.

🔵 **Expert version.** (`sql/10_ai_factory_registries.sql`, tab *AI Factory*)

| Component | Where | Notes |
|---|---|---|
| Agent Registry | `viewo_care.ai.agent_registry` | 4 agents with A2A-style **agent cards** (JSON); `retention_agent` = staging |
| Tool Registry | `viewo_care.ai.tool_registry` + live `tools/list` | read/write, consent, human-in-the-loop, data source per tool |
| Routing policy | `viewo_care.ai.model_routing_policy` | per use case: priority, SLO p95, max € per call, rationale |
| Model prices | `viewo_care.ai.model_prices` | EUR per 1 M tokens (live cost attribution) |
| Prompts | `care/prompts.py` | lookup MLflow Prompt Registry (`prompts:/viewo_care.ai.<name>@production`) → UC table `ai.prompt_registry` → local defaults; the version label is shown per step |
| Benchmark | `notebooks/01_benchmark_models.py` (job `viewo-care-benchmark`) → `ai.model_benchmark` | same case file as the agents, 9 model × use-case combinations, 2 runs each, deterministic ground-truth scorers + judge, p50 latency, € per call ([`evidence/history/first_deployment_2026-10-20/model_benchmark.md`](../evidence/history/first_deployment_2026-10-20/model_benchmark.md)) |

⏱️ **When it happens.** Registries are loaded at **app startup** (cached); the benchmark is **on demand**.

---

## 17. How everything is deployed

🟢 **For dummies.**
The whole environment is written down as a recipe. One command builds it in a workspace; the same command applies changes. A
daily job then runs the data journey end to end.

🔵 **Expert version.**
- **Declarative Automation Bundle** `viewo_agentic_care` (`databricks.yml` + `resources/01…10`, direct engine): catalog,
  schemas, volumes, pipeline, jobs, Lakebase project/catalog/synced tables, AI Search endpoint + index, model services +
  grants, both apps + resources, Genie space, dashboard, alerts. Variables: `catalog`, `warehouse_id`, `lakebase_project`,
  `experiment_id`, `workspace_url`.
- **What the bundle can't declare yet** (idempotent scripts): MLflow experiment with UC trace location
  (`tools/setup_mlflow.py`), UC registries/governance/views/policy functions (`sql/*.sql` via `tools/run_sql.py`), serving
  grants for the MCP role + Lakehouse Sync configs (`scripts/lakebase_setup.py`), policy attachment (UI).
- **Job `viewo-care-daily`**: `ingest_lakehouse` (pipeline) → `refresh_serving` (`00_refresh_serving.py`: start the 4
  synced-table pipelines + `sync_index`, wait) → `evaluate_agents` (`02_evaluate_agents.py`). Schedule 05:00 Europe/Dublin,
  **paused** in the demo workspace. Evidence run: `80000000000006` (123 s / 79 s / 95 s).
- Full order of commands: [OPERATIONS.md](OPERATIONS.md#deploy-from-scratch).

⏱️ **When it happens.** **Deploy time** and **daily**.

---

## 18. Real vs synthetic vs simulated

| Element | Status |
|---|---|
| Platform services (Lakeflow, UC, Lakebase, Unity AI Gateway, AI Search, MLflow, Apps, Genie, dashboard, alerts, jobs) | **Real**, running in an Azure Databricks workspace |
| Model calls, document AI, embeddings, Azure Speech | **Real** calls |
| Company, customers, bills, manual, telemetry, contact history, 45-day pilot | **Synthetic** (`data_gen/`) |
| CRM / BSS / OSS systems | **Simulated** by gold tables + MCP tools; writes are real Lakebase rows; the reboot effect is conversation-scoped |
| Euro figures | Token-based estimates and written assumptions ([`evidence/history/first_deployment_2026-10-20/business_case.md`](../evidence/history/first_deployment_2026-10-20/business_case.md)) |

---

## 19. Quick glossary

| Term | Meaning here |
|---|---|
| **A2A agent card** | JSON describing an agent's skills/inputs/outputs (Agent2Agent style); stored in `ai.agent_registry` |
| **DNI** | Spanish national ID (8 digits + control letter); identifies (does not verify) the caller. The calling number (ANI) is recorded but never used to identify |
| **AUTO CDC** | Lakeflow statement that applies inserts/updates/deletes from a change feed (SCD type 1 here) |
| **Auto Loader** | `STREAM read_files`: incremental, exactly-once file ingestion |
| **CDR** | Call detail record · one rated call |
| **Completeness check** | Code that fetches any evidence the planner model forgot, before the specialist reasons |
| **Containment** | Share of contacts solved by the AI without a human |
| **CPI rise** | Annual price adjustment linked to inflation (+€0.99 fibre, +€0.99 TV for the golden customer) |
| **Expectation** | Data-quality rule in Lakeflow (`EXPECT … ON VIOLATION DROP ROW` or warn) |
| **Fallback** | Next model the gateway tries when a destination fails |
| **FCR / AHT** | First-contact resolution / average handle time |
| **Golden customer** | Alex Byrne, `CUST-004217`, PIN 4817 · the deterministic demo story |
| **HYBRID search** | Semantic (vector) + keyword (BM25) retrieval in one query |
| **KI-2026-117** | Known issue: Smart Hub 6 WiFi radio fails after firmware 3.4.2; remote reboot fixes it (92 %) |
| **Lakehouse Sync** | CDC from Lakebase tables back to UC Delta history tables |
| **MCP** | Model Context Protocol · standard way to expose tools to agents |
| **Model service** | Unity AI Gateway object (UC securable) that routes a use case to one or more models |
| **NFX_LEGACY_OOB** | The legacy rating code that wrongly charges national fixed calls on unlimited plans |
| **Progressive response** | Speak the first finished agent's result while the other keeps working |
| **Service policy** | Gateway guardrail evaluated on each request (built-in or a UC SQL function) |
| **Synced table** | UC table copied into Lakebase Postgres for millisecond reads |
| **Trace / span** | MLflow record of one turn / one step inside it |
| **Truck roll** | Engineer visit (€95 in the business case) |
| **×140** | Scale factor from the 10,000-customer sample to Viewo's ~1.4 M customers |
