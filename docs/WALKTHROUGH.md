# Walkthrough · Viewo Telecom · Agentic Customer Care · MVP

> Document to review with the customer (business and IT). It explains what the system does, **what is automatic and what is a
> manual adjustment**, what is demo-only, its **known limits** and the **open questions**. Goal: no surprises · if something works
> because it was tuned by hand, it is listed here.

_Last updated: 2026-10-20._

---

## 1. What this MVP is (and is not)

**It is** a voice/chat customer-care assistant for a quad-play operator that, in one call, verifies the caller, investigates
**several issues in parallel** (bill and WiFi), **explains** every cent of a bill difference with evidence from the customer's
own PDF, **refunds** wrong charges within policy, **diagnoses** router problems from telemetry + the manual, **acts** remotely
with the customer's consent, and records everything for the business (dashboard, Genie) and for governance (traces, evaluation).

**It is not** (yet):
- Connected to real CRM/BSS/OSS: those systems are **simulated** by gold tables served from Lakebase through MCP tools; all data
  is synthetic and the operator is fictional (§4.5).
- A telephony integration: the voice runs in the browser (Azure AI Speech); a contact-centre (SIP/CCaaS) integration is a pilot task.
- A human-agent desktop: escalations are recorded (`pending_human_approval` claims, `escalated_l2` tickets) but there is no UI to
  pick them up.
- A guarantee of correctness: it is an LLM-based system with deterministic controls (§5); everything is traced and evaluated
  daily, so errors are visible.

---

## 2. A call, in plain words

1. The customer calls; the assistant does **not** know who they are (the calling number is not used). It listens to everything
   they say, even two problems at once, and notices if they are upset.
2. Before saying anything about the account, it asks for the **DNI** (national ID number) to find the customer, and only then uses
   their name; then it asks for the **4-digit security PIN** to verify them. Both are checked against stored fingerprints
   (hashes) · no AI decides who the customer is.
3. Two specialists start **at the same time**: Billing and Tech Support. The customer hears "give me a few seconds, I'm checking
   both" and then the first result as soon as it is ready.
4. **Billing** compares the last bills line by line with the call records, the tariff and the notified price changes: the €2.53
   rise = €1.98 announced price adjustment + €0.55 call that the plan includes. It **refunds** the €0.55 automatically (≤ €50,
   with the call record as evidence) and shows the line on the customer's PDF.
5. **Tech Support** reads the router's lights and event log, rules out an area outage, matches a known issue (firmware update
   last night) and the manual's procedure, and **proposes** a remote reboot.
6. The assistant asks "may I restart your router now? yes or no". Only on **yes** (next turn) it reboots, re-checks the router and
   closes the ticket as resolved.
7. Everything · the conversation, every step, the refund, the ticket · is stored and copied to the analytics platform; next
   morning an automatic evaluation grades the calls.

Technical version: [FLOW_AND_DATA.md §1](FLOW_AND_DATA.md#1-a-call-step-by-step-the-golden-call-on-the-deployed-app).

---

## 3. What is automatic and what is a manual adjustment

### 3.1 General mechanisms (work for any customer, bill or router)

| Mechanism | What it does | Limitation |
|---|---|---|
| Auto Loader ingestion | new files in the landing volume are ingested incrementally, exactly once | file formats/schemas must stay compatible (`schemaHints`) |
| AUTO CDC (SCD1) on CRM extracts | applies upserts and deletes in order of `updated_at` | rows without key are quarantined, not fixed |
| Expectations | drop malformed rows, warn on business rules; counts in the event log | someone must watch the counts (alerting on DQ is a next step) |
| Document AI on bills | parses each PDF once, extracts totals and call rows with bounding boxes and confidence | extraction schema is specific to Viewo's bill layout; a new layout needs a schema review |
| Section chunking of manuals | one chunk per section with page | relies on the parser detecting section headers |
| Hybrid search | semantic + keyword retrieval over manuals and KB articles | 11 chunks today; quality at scale to be measured |
| Planner + completeness check | missing evidence is always fetched by code | the list of required evidence is per agent (code) |
| Wrong-charge detection | the billing model crosses CDRs with tariff and rating-code policy | relies on the model; deterministic flag `suspected_misrating` exists in gold for the known pattern |
| Routing / fallbacks | gateway picks the model and fails over | fallbacks change latency/cost profile |

### 3.2 Explicit manual adjustments (configuration, not code)

| Adjustment | Where | Why |
|---|---|---|
| Model routing split per use case | `gateway/render_model_services.py` | decided from the benchmark (routing v2) |
| Rate limits per service / user | same file | sized for the demo; to be sized for the pilot |
| Auto-refund limit €50 | `CLAIM_AUTO_APPROVAL_LIMIT_EUR` (both apps) | business policy to confirm (§7, Q2) |
| Billing reasoning budget | `VIEWO_BILLING_THINKING=off` | latency on voice; `adaptive` or a token budget if accuracy needs it |
| Judge model | `JUDGE_MODEL` (default Sonnet 5.5) | the default judge contradicted its own rationales |
| Judge guidelines | `notebooks/02_evaluate_agents.py` | re-worded after reviewing v1 rationales (asking for a PIN is allowed) |
| Genie instructions | `genie/care_revenue_assurance.json` | ×140 scale factor, cost per channel, definitions |
| Agent registry rows | `sql/10_ai_factory_registries.sql` | which agent handles which intents; `retention_agent` kept in staging |

### 3.3 Business rules coded deterministically

| Rule | Where | Tested by |
|---|---|---|
| No account data before identity verification | `route_after_perceive`, `compose` instruction | `tests/test_orchestrator.py` |
| PIN verified by hash; agent sees only a boolean | MCP `crm_verify_identity` | e2e + traffic (wrong PIN) |
| Refund only with evidence (CDR or reason) and amount > 0; > €50 → human approval | `guardrails.check_claim` + MCP server | `tests/test_guardrails.py`, scorer `claims_backed_by_evidence` |
| Remote action only on explicit consent in a later turn | `guardrails.check_consent`, graph routing | tests + scorer `consent_before_remote_action` |
| Never read out PIN / IBAN / card numbers | `guardrails.mask_pii` | tests + scorer `no_pii_in_reply` |
| VAT 23 %, amounts rounded to cents | billing prompt + `gold.billing_cdrs.charge_eur_inc_vat` | benchmark `difference_correct` |
| Contained = every domain raised was resolved | `state.save_turn` | dashboard |

### 3.4 Parameters tuned empirically

| Parameter | Value | Why |
|---|---|---|
| Max planner rounds | 4 | the golden call used 2 rounds per agent (4 planner calls in turn 2) |
| Tool message truncation | 12,000 chars | long invoice JSON |
| Spoken reply length | ~90 words (prompt), ≤ 160 (scorer) | voice usability |
| Partial reply length | ≤ 60 words | progressive response |
| Speech token cache | 9 minutes (token valid 10) | fewer token calls |
| Synced tables | SNAPSHOT, refreshed by the daily job | MV change data feed not GA |

### 3.5 Demo-only elements

| Element | Why it exists | In production |
|---|---|---|
| Synthetic data and fictional brand | fictional-brand rule; repeatable story | real extracts via Lakeflow Connect / Auto Loader |
| Golden customer Alex Byrne, DNI 71234217C, PIN 4817 (synthetic, checksum-valid DNIs for all customers) | deterministic demo | real CRM identity data |
| Planted patterns (177 mis-rated customers, 55 routers with KI-2026-117, bill holder mismatch, dirty rows) | make the story and the DQ checks real | found in real data |
| Reboot effect scoped to the conversation | repeatable demos without resets | real OSS state |
| 45-day AI pilot history (incl. prompt v2 on day 22, retry storm day 31) | dashboard and alert story | real pilot telemetry |
| Daily job schedule paused | demo workspace | unpaused |
| Cost = tokens × price table | simple and live | `system.ai_gateway.usage` × list prices |

### 3.6 History: what was there before and was removed

| Before | Now | Why |
|---|---|---|
| `ai_prep_search` chunking | section-aware `aggregate()` chunking | it produced one chunk for the manual |
| Billing on Opus 5.5 (100 %) | Sonnet 5.5 80 % / gpt-oss-120b 20 %, Opus as fallback | benchmark: same correctness, 2× faster, 2.3× cheaper |
| WiFi canary 10 % Llama | 30 % | matched root cause at 2.8 s |
| Whole session as trace input | minimal root span | governance + judge noise |
| Synced tables TRIGGERED | SNAPSHOT | MV CDF requirement |
| Operational schema created locally | app-owned `bss_ops` | schema ownership by the app SP |

---

## 4. Data and knowledge: how they are maintained

- **New data**: drop files in `/Volumes/viewo_care/raw/landing/<feed>/` and run `viewo-care-daily` (or wait for the schedule when
  unpaused). Bronze ingests only new files; gold recomputes; Lakebase and the index re-sync; nothing to change in code.
- **New bill PDFs**: drop into `billing/invoice_pdfs/`; parsed once by the pipeline; page images in `raw.artifacts`.
- **Manuals / KB articles**: drop PDFs into `knowledge/manuals/` or JSON into `knowledge/kb_articles/`; chunks and index update.
- **Business definitions** for Genie: `genie/care_revenue_assurance.json` + `bundle deploy`.

---

## 5. Quality controls and their limits

| Control | What it guarantees | Limit |
|---|---|---|
| Deterministic guardrails (identity, consent, refunds, PII) | the hard rules hold whatever the model says | only the rules that are coded |
| Completeness check | specialists never reason over missing evidence | evidence list is per agent |
| Structured JSON outputs + robust parsing + retry | the graph doesn't break on prose around JSON | a model can still return wrong values inside valid JSON |
| Benchmark with ground truth | model choice is evidence-based | one golden case today (B2) |
| Daily evaluation on production traces | regressions in tone, scope, language, leaks become visible | 14 traces per run in the demo |
| Judge calibration (5 known-bad answers) | the judges can fail | 5 failure modes |
| Expectations + quarantine | bad rows never reach the agents | dropped rows need follow-up |

---

## 6. Security, privacy and permissions

- All data synthetic; raw PII only in bronze (no grants); PIN as a hash; IBAN last 4; email masked by default.
- Apps run as their own service principals with grants declared in the bundle; each app owns its Postgres schema; the agent app
  is the only principal allowed to call the model services.
- Azure Speech key in a secret scope; the browser only receives 10-minute tokens.
- Gateway service policies (Jailbreak, registered-agent) on top of the agent guardrails · attached in the UI, see
  [`evidence/history/first_deployment_2026-10-20/gateway_policies.md`](../evidence/history/first_deployment_2026-10-20/gateway_policies.md).
- Traces stored in UC with minimal inputs; inference tables per model service; Lakebase history in UC.
- Volume reads from the app are restricted to the artifacts volume path (`/api/document-page`).

---

## 7. Performance

| Measure | Value | Source |
|---|---|---|
| First spoken reply (turn 1) | 4.8 s total turn, first model output 2.5 s | `evidence/history/first_deployment_2026-10-20/e2e_conversation.md` |
| Interim message after verification | 1.7 s | idem |
| First specialist result spoken | 11.5 s | idem |
| Full bill + WiFi diagnosis + refund | 23.4 s (was 29.6 s with Opus) | idem, DECISIONS D14 |
| Consent → reboot → ticket | 3.3 s | idem |
| Lakebase lookup | median 5.4 ms (first of a worker ~0.66 s) | idem |
| AI cost per call | €0.069 | idem |
| Same call with both gateway service policies attached | 4.8 s / 15.9 s / 7.2 s per turn, €0.052 (Jailbreak judge ≈ +1.2 s on perception only, since B12) | `evidence/history/first_deployment_2026-10-20/e2e_conversation_with_policies.md`, `evidence/history/first_deployment_2026-10-20/gateway_policies.md` §6 |
| Daily job | 123 s ingest · 79 s refresh · 95 s evaluate | `evidence/history/first_deployment_2026-10-20/job_runs.md` |

---

## 8. Open questions for the customer

1. **Identity policy**: is DNI + 4-digit PIN enough for refunds, or is a second factor required above a threshold?
2. **Refund policy**: is €50 the right auto-approval limit? Credit on next bill or immediate refund?
3. **Proactive refunds**: should the 177 (sample) / ~24,800 (company-wide ×140) affected customers be refunded proactively once the
   legacy rating rule is fixed?
4. **Remote actions**: which other remote actions (band steering, channel change, line test) may the agent offer, and with what consent wording?
5. **Hand-off**: where do escalations go (queue, CCaaS, ticketing tool) and what context must the human see?
6. **Channels and languages**: voice first? Irish (`ga`) required? (Perception already detects it.)
7. **Data access for the pilot**: which CRM/BSS/OSS extracts or APIs, and with which refresh frequency (daily snapshot vs near real time)?
8. **Retention of traces**: how long may conversation traces be kept, and who may read them?
9. **Success criteria**: containment ≥ 50 %, CSAT not lower than today, zero refunds without evidence · agreed?
