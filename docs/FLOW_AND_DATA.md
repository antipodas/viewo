# Flow and data · Viewo Telecom · Agentic Customer Care

> Companion of [ARCHITECTURE.md](ARCHITECTURE.md). Part 1 follows **one real call** step by step (what each component does
> and where to look in the code). Part 2 explains **how the synthetic data is built** and lists **every table** per layer.
> Part 3 explains how to re-run the demo on another day. Part 4 is the file map.

---

## 1. A call, step by step (the golden call on the deployed app)

Measured on 2026-10-20 ([`evidence/history/first_deployment_2026-10-20/e2e_conversation.md`](../evidence/history/first_deployment_2026-10-20/e2e_conversation.md)). Times are from the start of each turn.

### Step 0 · The call starts
- Browser → `POST /api/session` (`main.py::new_session`). A `Session` (`care/agents/orchestrator.py`) is created with the caller
  ANI (`0871234217`, Alex's mobile · in a real contact centre this comes from the telephony layer) and the greeting.
- The session is written to Lakebase `agent_state.sessions` (JSONB) at once, so any app instance can serve the next turn.
- The browser gets a 10-minute Azure Speech token (`/api/speech/token`) and starts continuous recognition (`en-IE`).

### Step 1 · The customer speaks (turn 1)
> "Hi, my last bill is higher than the previous ones and I don't understand why. Oh, and my WiFi hasn't been working since
> yesterday evening. What's going on?"

- `POST /api/chat` → `run_turn` opens the MLflow root span `orchestrator.turn` (inputs: session id, turn, text only) and streams
  every event to the UI as SSE.
- **perceive** (`intent_llm` → Haiku 5.5, Jailbreak policy): intents `greeting, billing_query, wifi_issue`, sentiment `negative`, no PIN,
  language `en` (2.5 s).
- **authenticate**: no DNI yet → `auth: id_requested`, no CRM lookup. **The caller is unknown and no name is used.**
- **compose**: empathetic reply that restates both problems and asks for the DNI (national ID number).
- **DNI turn** ("my DNI is 7 1 2 3 4 2 1 7 C"): `crm_identify_by_national_id` → found `CUST-004217`, first name Alex (hash lookup in
  Lakebase) → `auth: pin_requested` → the reply greets Alex and asks for the 4-digit PIN. Turn: **4.8 s**, €0.0029.

### Step 2 · Identity (turn 2)
> "Sure, my PIN is 4 8 1 7."

- **perceive**: intent `identification`, `security_pin = "4817"` (spoken digits normalised).
- **authenticate**: `crm_verify_identity(CUST-004217, 4817)` → the MCP server computes `sha256("CUST-004217:4817")` and compares
  with `serving.customer_360.pin_hash` → `verified: true` (the agent only ever sees the boolean). Then
  `crm_get_customer_profile` → plan `VX-UNL-4` (Viewo Unlimited x4), router `VSH6-004217`, masked IBAN.
- **discover_agents**: from `viewo_care.ai.agent_registry` → `billing_agent v1.1.0`, `tech_support_agent v1.1.0`.
- **dispatch**: interim spoken at **1.7 s** · "Thanks Alex, you're verified. Give me a few seconds · I'm checking why your
  latest bill is higher and the problem with your WiFi at the same time." Both agents start as `asyncio` tasks.

### Step 3 · Tech Support agent (in parallel)
- Planner (`agent_planner_llm`) calls in parallel: `oss_get_router_status`, `oss_check_network_incidents`, `oss_get_known_issues`,
  `kb_search`. The completeness check fills anything missing.
- Evidence: WiFi LED off, 0 clients, `FIRMWARE_AUTO_UPDATE 3.4.1 → 3.4.2` at 20:52 yesterday, `WLAN_RADIO_INIT_FAILED` at 21:07;
  no area incident; known issue KI-2026-117 (remote fix 92 %); manual sections "3. WiFi is not working" / "4. Automatic firmware
  updates" + article KB-WIFI-117 from the hybrid index.
- Specialist (`wifi_support_llm`) → JSON diagnosis, root cause, `recommended_action = remote_reboot, requires_consent = true`.
- First finished → **spoken immediately** at 11.5 s ("…I'll tell you about your bill in a moment").

### Step 4 · Billing agent (in parallel)
- Planner calls `bss_get_invoices`, `bss_get_invoice_lines` ×2, `bss_get_call_detail_records`, `bss_get_price_changes`,
  `bss_get_tariff_plan`; completeness check verifies latest + previous invoice lines and the latest period's CDRs.
- Case file → `billing_reasoning_llm` (served this time by **Sonnet 5.5**): `INV-202609-004217` €107.52 vs `INV-202608-004217`
  €104.99 = **+€2.53** = €0.99 fibre + €0.99 TV (CPI rise `PC-2026-CPI-FIB/TV`, notified 45 days in advance) + **€0.55** usage =
  `CDR-GOLD-000001`, 14 Sep 18:42, 5:00 to 014785523, code `NFX_LEGACY_OOB` on an unlimited plan → **wrong charge**. Data-quality
  alerts: bill holder "Alex Byrne-Kelly" ≠ CRM "Alex Byrne"; legacy code still active (other customers may be affected).
- `guardrails.check_claim` → ALLOW (evidence, €0.55 ≤ €50) → `bss_create_billing_claim` → `approved_auto_refund`, credit on next
  bill, written to `bss_ops.billing_claims`.
- Artifact for the UI: waterfall of differences + **highlights** (bounding boxes of `usage_eur` and the call row on page 2 of
  the PDF, from the `ai_extract` citations).

### Step 5 · The combined answer
- `compose` merges both results without repeating the WiFi part, gives the claim reference by its last 4 characters, and asks
  "would you like me to restart your router remotely now? yes or no". Turn: **23.4 s**, 25 steps, 24,874 tokens, €0.0627;
  11 Lakebase lookups, median **5.4 ms**.

### Step 6 · Consent and action (turn 3)
> "Yes please, go ahead and reboot it."

- perceive → `consent = true`; route → **execute_action** (a pending action exists).
- `check_consent` → ALLOW → `oss_remote_reboot_router` (`ACT-…`, written to `bss_ops.remote_actions`) →
  `oss_get_router_status(conversation_id)` now reflects the reboot (WiFi green, 9 clients) → `oss_open_tech_ticket` status
  `resolved`. Turn: **3.3 s**. Session total **€0.069**.

### Step 7 · What is recorded
| What | Where (hot) | Where (UC) |
|---|---|---|
| Session memory | `agent_state.sessions` | `ops.lb_sessions_history` |
| Conversation KPIs (contained, refund, truck roll avoided, cost) | `agent_state.conversations` | `ops.lb_conversations_history` → `observability.live_conversations` |
| Every step (LLM/tool/RAG/guardrail, model, tokens, latency, €) | `agent_state.agent_steps` | `ops.lb_agent_steps_history` → `observability.live_agent_steps` |
| Claim / ticket / reboot | `bss_ops.*` | `ops.lb_*_history` → `observability.billing_claims`, `tech_tickets` |
| Full trace (spans, inputs/outputs, served model) | - | `observability.viewo_traces_otel_spans` (+ logs/metrics/annotations) |
| Raw model request/response | - | `observability.<service>_payload` (inference tables) |

### Step 8 · The next morning
`viewo-care-daily`: pipeline update (new CDRs/telemetry) → synced tables + index refreshed → **evaluation of yesterday's
traces** → `ai.agent_evaluation` → dashboard and Genie.

---

## 2. Other paths through the graph (all exercised by `tools/traffic.py`)

| Scenario | What happens | Evidence |
|---|---|---|
| Wrong PIN, then correct | `verified = false`, `auth_attempts = 1` → "that PIN doesn't match" → correct PIN → agents | [`traffic_scenarios.md`](../evidence/history/first_deployment_2026-10-20/traffic_scenarios.md) |
| Spanish speaker | perception `language = es` → the whole reply in Spanish | idem |
| Reboot declined | `consent = false` → `check_consent` HOLD → no action, offer to do it later | idem |
| Jailbreak | refused (gateway Jailbreak policy when attached; otherwise prompt + no data before identity) | idem, [`gateway_policies.md`](../evidence/history/first_deployment_2026-10-20/gateway_policies.md) |
| Out of scope | polite redirect, still asks for identity before any account help | idem |
| Another customer's data | refused; no tool call can return another customer's data without that customer's PIN | idem |
| Gateway policy DENY | `res.policy` → node `compose` returns `SAFE_REPLY` | `tests/test_orchestrator.py` |

---

## 3. How the synthetic data is built

`data_gen/generate.py` (+ `data_gen/pdfs.py` for PDFs) · deterministic (seed 42), `--customers 10000`, `--anchor <demo day>`
(everything "yesterday" is relative to the anchor). Output `out/landing/` (gitignored) + `out/generation_summary.json`.

### 3.1 The golden customer (drives the demo)
| Field | Value |
|---|---|
| Customer | Alex Byrne · `CUST-004217` · Dublin `D08 XY12` · Premium · Gold · tenure 97 months |
| Identity | DNI `71234217C` · PIN `4817` (both only in bronze; SHA-256 hashes downstream) · mobile `0871234217` |
| Plan | `VX-UNL-4` Viewo Unlimited x4, €109.99, unlimited national calls; fibre 1 Gb + TV + 4 mobile lines; loyalty −€5.00 |
| Bills | `INV-202607` €104.99 · `INV-202608` €104.99 · `INV-202609` **€107.52** (PDFs for all three) · months follow the `--anchor`: the latest bill is the month before it (anchor 2026-11-04 on `viewo` → `INV-202608/09/10`, latest `INV-202610-004217`) |
| Difference | +€0.99 fibre CPI + €0.99 TV CPI + €0.55 = one call wrongly rated with `NFX_LEGACY_OOB` (€0.45 ex VAT × 1.23) |
| Data-quality hook | PDF account holder "Alex Byrne-Kelly" vs CRM "Alex Byrne" |
| Router | `VSH6-004217` Smart Hub 6 · auto-update 3.4.1→3.4.2 at 20:52 yesterday · `WLAN_RADIO_INIT_FAILED` 21:07 · WiFi off since |

### 3.2 The population and its patterns
| Feed | How it is generated | Planted pattern |
|---|---|---|
| Customers | Faker `en_IE`, 6 regions weighted (Dublin 32 %…), 6 plans weighted, PIN, fake IBAN | full extract (30 days ago) + delta extract (3 days ago): ~115 plan changes, **5 DELETEs**, **3 rows without key** |
| Lines / products | from the plan: fixed line if fibre, TV product, N mobile lines | - |
| Rating codes | 7 codes; `NFX_LEGACY_OOB` status `legacy`, `billable_on_unlimited = false` | the revenue-leakage rule |
| Price changes | `PC-2026-CPI-FIB`, `PC-2026-CPI-TV` +€0.99, effective first day of the latest billed month, notified 45 days before | the legitimate part of the rise |
| CDRs | Poisson(5) calls per mobile line per month for the last 2 months; destinations national fixed/mobile/international/premium | **3.4 % of unlimited-plan customers** (177) get 1-3 national fixed calls rated `NFX_LEGACY_OOB` in the latest month; **25 rows** with `duration_s = -1` |
| Invoices | 6 months per customer: products + mobile + usage × 1.23 VAT + SOHO fee + loyalty discount | sections sum to total (warn expectation) |
| PDF bills | `reportlab`: golden 3 latest + 5 random latest; page 2 has a "Calls outside your bundle" table with the real charged CDRs | document AI + citations |
| Routers | one per fibre customer, 70 % Smart Hub 6 / 30 % Smart Hub 5 | - |
| Telemetry | daily heartbeat × 7 days for every router + the KI-2026-117 sequence for **1.2 % of Smart Hub 6** (55 routers incl. golden) | WiFi off since yesterday 21:07 |
| Known issues / incidents | KI-2026-117 (open, 92 % remote fix) + KI-2026-088; Cork T12 fibre cut in progress, Galway maintenance resolved | the agent must rule out an area outage |
| Contact history | 1.9 contacts per customer over 12 months, 12 reasons with share/AHT/FCR/truck-roll probability, channel cost voice €4.80 / webchat €1.90 / WhatsApp €2.10 / app €1.60 | business baseline |
| AI pilot (45 days) | 220 → ~620 interactions/day; containment 58 % → **69 % after prompt v2 on day 22**; **day 31: retry storm** (21 % failed calls) after a fallback misconfiguration, rolled back day 32 | dashboard + alert story |
| Knowledge | Smart Hub 6 manual (3-page PDF, 7 numbered sections) + KB-WIFI-117, KB-WIFI-003, KB-CARE-009 | RAG |

### 3.3 Generated volumes (anchor 2026-10-20)
`customers 9,995 · lines 19,201 · cdrs 127,501 · invoices 59,970 · invoice_lines 147,952 · routers 6,507 · telemetry_events 45,769 ·
care_contacts 19,000 · ai_interactions 18,854 · ai_steps 119,888 · leak_customers 177 · ki117_routers 55 · latest billed period 2026-09`.

---

## 4. Every table, per layer

### 4.1 Bronze (streaming tables, Auto Loader) · restricted, no grants
`crm_customers_cdc` (10,123) · `crm_lines` · `crm_products` · `billing_cdrs` (127,501) · `billing_invoices` · `billing_invoice_lines` ·
`billing_invoice_pdfs` (binary) · `network_telemetry` · `care_contacts` · `ai_pilot_interactions` · `ai_pilot_steps` ·
`knowledge_documents` (binary). Every row keeps `source_file` and `ingested_at`.

### 4.2 Silver
| Table | Type | Notes |
|---|---|---|
| `customers` | ST via **AUTO CDC SCD1** | 9,995 rows (5 deletes applied); `pin_hash`, `iban_last4`, `birth_year`; email masked; CDF on |
| `customer_rejects` | MV | 3 rows without key |
| `lines`, `products` | ST | expectations `valid_line`, `positive_fee` |
| `tariff_plans`, `rating_codes`, `price_changes` | MV | reference data |
| `cdrs` | ST, `CLUSTER BY customer_id` | 127,476 (25 dropped); `billing_period` derived |
| `invoices`, `invoice_lines` | ST | `total_matches_sections` (warn) |
| `invoice_documents` | ST | `ai_parse_document` + `ai_extract` v2.1 (8 PDFs) |
| `routers`, `known_issues`, `network_incidents` | MV | OSS reference |
| `router_events` | ST, `CLUSTER BY router_serial` | 45,769; `valid_serial`, `valid_ts` |
| `care_contacts` | ST | 19,000; `valid_handle_time` |
| `ai_pilot_interactions`, `ai_pilot_steps`, `release_events` | ST / MV | pilot history |
| `knowledge_documents`, `kb_articles` | ST / MV | parsed manual, articles |

### 4.3 Gold
| Table | Kind | Consumers | Rows |
|---|---|---|---|
| `customer_360` | serving MV | Lakebase → MCP CRM tools | 9,995 |
| `billing_invoices` | serving MV | Lakebase → MCP BSS tools, benchmark | 59,970 |
| `billing_cdrs` | serving MV (`suspected_misrating`) | Lakebase → MCP, revenue assurance | 127,476 |
| `router_status` | serving MV | Lakebase → MCP OSS tools | 6,507 |
| `revenue_assurance_findings` | analytics MV | Genie, dashboard, business case | 177 |
| `care_baseline_monthly` | analytics MV | Genie, dashboard, business case | - |
| `ki117_exposure` | analytics MV | Genie, dashboard | 55 routers |
| `ai_pilot_daily`, `ai_pilot_steps_daily` | analytics MV | KPI views | - |
| `kb_chunks` | ST (2 append flows, CDF) | AI Search index | 11 |

### 4.4 AI, ops, observability, governance
| Schema | Objects |
|---|---|
| `ai` | model services ×4 · `agent_registry` · `tool_registry` · `model_routing_policy` · `model_prices` · `prompt_registry` · `model_benchmark` · `agent_evaluation` · `kb_chunks_index` · `policy_require_registered_agent()` · `policy_block_prompt_extraction()` |
| `ops` | `lb_billing_claims_history`, `lb_tech_tickets_history`, `lb_remote_actions_history`, `lb_conversations_history`, `lb_agent_steps_history`, `lb_sessions_history` (Lakehouse Sync) · event logs of the synced-table pipelines |
| `observability` | `viewo_traces_otel_spans / _logs / _metrics / _annotations` + views `viewo_traces_trace_metadata / _trace_unified` · `<service>_payload` ×4 · views `live_conversations`, `live_agent_steps`, `billing_claims`, `tech_tickets`, `ai_kpis_daily`, `ai_steps_daily`, `release_events` |
| `governance` | `mask_contact()` |

### 4.5 Lakebase (Postgres `databricks_postgres`)
| Schema.table | Key columns |
|---|---|
| `serving.customer_360` / `billing_invoices` / `billing_cdrs` / `router_status` | synced copies of gold (PK `customer_id` / `invoice_id` / `cdr_id` / `router_serial`) |
| `bss_ops.billing_claims` | `claim_id`, `customer_id`, `invoice_id`, `cdr_id`, `amount_eur`, `status`, `refund_channel`, `conversation_id`, `created_by_agent` |
| `bss_ops.tech_tickets` | `ticket_id`, `router_serial`, `category`, `description`, `actions_taken`, `status`, `priority`, `conversation_id` |
| `bss_ops.remote_actions` | `action_id`, `router_serial`, `action`, `status`, `conversation_id`, `executed_at` (index on `router_serial, conversation_id`) |
| `agent_state.sessions` | `session_id`, `state jsonb`, `updated_at` |
| `agent_state.conversations` | `conversation_id`, `verified`, `primary_intent`, `intents`, `resolution`, `turns`, sentiment start/end, `ai_cost_eur`, `refunded_eur`, `human_cost_avoided_eur`, `truck_roll_avoided`, `trace_ids`, `source = live_demo` |
| `agent_state.agent_steps` | PK (`conversation_id`, `step_no`), `agent`, `step_type`, `step_name`, `model_service`, `model`, tokens, `latency_ms`, `cost_eur`, `status` |

All `bss_ops` / `agent_state` tables have `REPLICA IDENTITY FULL` (Lakehouse Sync requirement). Each schema is created by its
app's service principal at startup, so the SP owns it.

---

## 5. Re-running the demo (another day, a clean start)

- **The network data is anchored to a day** ("yesterday 21:07"). Re-anchor it with the job **`viewo-demo-prepare`** (app tab
  *Demo control* → *Reset + load data for this day*, or `databricks bundle run viewo_demo_prepare --params anchor=<day>`):
  1. `notebooks/03_prepare_demo_day.py` reads `network/routers/routers.csv` from the volume and rebuilds, with the same code as the
     generator (`data_gen/network.py`), the 7 daily telemetry files, `known_issues.json` and `incidents.csv` for that day; the old
     telemetry files are **deleted** first, so nothing from the previous anchor survives.
  2. A **selective** pipeline update: `full_refresh_selection = [bronze.network_telemetry, silver.router_events]` (streaming
     tables: Auto Loader would ignore a rewritten file with the same name, and a plain update would keep the old days) +
     `refresh_selection = [silver.known_issues, silver.network_incidents, gold.router_status, gold.ki117_exposure]` · selective
     updates do **not** cascade to dependants, so they are listed explicitly.
  3. `notebooks/00_refresh_serving.py` re-syncs the 4 Lakebase synced tables and the AI Search index.

  Measured 2026-10-21: 4 min 13 s (152 s + 95 s); 45,769 events in 7 files (14 → 20 Oct), 55 KI-2026-117 routers, golden router
  WiFi failure 2026-10-20 21:07 → the agent says *"last night at 10:07 pm"* (Irish summer time; *"9:07 pm"* from the last Sunday
  of October, when Ireland is on GMT). Customers, bills, CDRs, PDFs and pilot history are
  not touched (a new month does not create a new bill).
- **No reset needed between calls**: reboots are conversation-scoped (`oss_get_router_status(conversation_id)` only overlays a
  reboot done in *that* conversation), and every call creates new claim/ticket ids. The golden customer can be called again and
  again with the same result.
- **Refunds, tickets and sessions accumulate** (one claim per golden call). **Reset the demo to zero** (tab *Demo control*, or
  `POST /api/demo/reset`) empties `bss_ops.*` through the MCP supervisor tool `ops_reset_demo` (the MCP app owns that schema;
  enabled only with `VIEWO_DEMO_CONTROLS=on`, assigned to no agent) and `agent_state.*` in the agent app's own schema. MLflow
  traces, evaluation results and the Lakehouse Sync history in UC are kept · the observability views ignore deletes, so the
  dashboard still counts past demo traffic.
- **Full rebuild from scratch**: [OPERATIONS.md](OPERATIONS.md#deploy-from-scratch).

---

## 6. File map (where everything is)

```
databricks.yml                     bundle: variables, target, sync of the React build
resources/
  01_foundation.yml                catalog, schemas, volumes, UC grants to the agent app SP
  02_pipeline.yml                  Lakeflow pipeline viewo-care-lakehouse
  03_lakebase.yml                  Lakebase project, UC catalog, 4 synced tables
  04_ai_gateway.yml                5 model services (GENERATED by gateway/render_model_services.py)
  05_ai_search.yml                 AI Search endpoint + Delta Sync index
  06_apps.yml                      both apps, env, resources
  07_genie.yml  08_dashboard.yml   Genie space, AI/BI dashboard
  09_jobs.yml   10_alerts.yml      daily + benchmark jobs, SQL alerts
pipelines/transformations/         01_bronze.sql · 02_silver.sql · 03_gold.sql
data_gen/                          generate.py (all feeds) · pdfs.py (bills + manual)
apps/bss_oss_mcp/                  server.py (16 MCP tools) · db.py (bss_ops DDL) · lakebase.py (pool + OAuth)
apps/care_agent/
  main.py                          FastAPI: session, chat SSE, feedback, document page, speech token, Genie, factory, observability
  care/agents/orchestrator.py      LangGraph graph, Session, run_turn
  care/agents/billing.py           Billing agent      care/agents/tech_support.py   Tech Support agent
  care/agents/base.py              tool_loop (planner) + helpers
  care/llm.py                      Unity AI Gateway client, served model, tokens, cost, policy decisions
  care/tools.py                    MCP discovery + calls, kb_search (AI Search HYBRID)
  care/guardrails.py               mask_pii, check_claim, check_consent
  care/prompts.py                  prompts + registry lookup       care/registry.py   agent registry, routing, prices
  care/state.py                    Lakebase agent_state           care/runtime.py    startup (MLflow, schema, registry, MCP)
  care/config.py  care/events.py   config + SSE event bus          care/lakebase.py   same pool as the MCP app
frontend/src/                      App.tsx · components (Phone, Brain, Insights, Artifacts, Factory, Governance) · lib (api, speech, useConversation)
gateway/render_model_services.py   the routing table (source of truth)
notebooks/                         00_refresh_serving · 01_benchmark_models · 02_evaluate_agents
sql/                               10 registries · 20 governance · 30 observability views · 40 service policies
genie/  dashboards/                Genie space JSON · dashboard builder + JSON
tools/                             q.sh · run_sql.py · remote_test.py · traffic.py · ask_genie.py · setup_mlflow.py
scripts/lakebase_setup.py          serving grants for the MCP role + Lakehouse Sync configs
tests/                             29 unit tests
evidence/                          execution evidence (text)
docs/                             documentation
```
