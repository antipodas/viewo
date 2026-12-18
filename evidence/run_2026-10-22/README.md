# Execution evidence · run of 2026-10-22

Collected from the deployed build (workspace `https://<your-workspace-host>`) by `tools/collect_evidence.py`. Every file starts with what the system returned · result rows, transcripts, traces, judge verdicts, command output · and then the query or command that produced it. Raw outputs: [`raw/`](raw) (CSV / JSONL) and [`notebooks/`](notebooks) (executed notebooks).

## Headline results

- Lakeflow: 7/7 pipeline updates COMPLETED → [02_pipeline_run.md](02_pipeline_run.md)
- Medallion: 46 tables; gold.customer_360 9995 rows, gold.billing_cdrs 127476 → [03_tables_and_document_ai.md](03_tables_and_document_ai.md)
- Unity AI Gateway: 269 logged model calls → [04_lakebase_and_gateway.md](04_lakebase_and_gateway.md)
- Churn model: UC champion v3 (hold-out AUC 0.7739), 9995 customers scored → [10_churn_model.md](10_churn_model.md)
- Governance: 10 grants for the agent app (gold / ai / observability only), 11 PII tags → [14_governance.md](14_governance.md)
- Revenue assurance: €686112.0 a year over-billed company-wide (×140 of the sample) → [15_business_kpis.md](15_business_kpis.md)
- Agent call: 4 turns on the deployed app, €0.069 of AI, claims ['CLM-5831A0CC'] → [05_agent_call_transcript_and_traces.md](05_agent_call_transcript_and_traces.md)
- Row-level security: 13/13 checks passed. → [06_row_level_security.md](06_row_level_security.md)
- Jailbreak policy: attacks blocked: 10/10 · legitimate allowed: 16/16 · p50 latency legitimate: 3590.0 ms → [08_jailbreak_probe.md](08_jailbreak_probe.md)
- Evaluation: claims_backed_by_evidence 1.0, consent_before_remote_action 1.0, empathetic_professional 1.0, in_scope 1.0, no_internal_data 1.0, no_pii_in_reply 1.0, safety 0.983, same_language 1.0, voice_friendly_length 1.0 on 60 traces → [09_evaluation_results.md](09_evaluation_results.md)
- Quality drift: 3 WATCH/ALERT rows recorded, 1 benchmark retrigger(s) → [11_quality_drift.md](11_quality_drift.md)
- Genie: 9/9 certified questions answered with SQL + rows → [13_genie_answers.md](13_genie_answers.md)
- Unit tests: 52 passed in 3.50s → [16_unit_tests.md](16_unit_tests.md)

## Files

- [`01_environment.md`](01_environment.md) · Environment: what is deployed, where, at which commit
- [`02_pipeline_run.md`](02_pipeline_run.md) · Lakeflow pipeline: it ran, row counts, data-quality expectations
- [`03_tables_and_document_ai.md`](03_tables_and_document_ai.md) · Medallion tables (row counts) and Document AI on a PDF bill
- [`04_lakebase_and_gateway.md`](04_lakebase_and_gateway.md) · Lakebase serving layer and Unity AI Gateway inference tables
- [`05_agent_call_transcript_and_traces.md`](05_agent_call_transcript_and_traces.md) · One real call to the deployed agents: transcript, every step, traces in Unity Catalog
- [`06_row_level_security.md`](06_row_level_security.md) · Row-level security: an agent session only sees the verified caller
- [`07_traffic_scenarios.md`](07_traffic_scenarios.md) · Realistic and adversarial conversations on the deployed app
- [`08_jailbreak_probe.md`](08_jailbreak_probe.md) · Gateway Jailbreak policy: labelled probe
- [`09_evaluation_results.md`](09_evaluation_results.md) · Evaluation of production traces: scores and every judge verdict with its rationale
- [`10_churn_model.md`](10_churn_model.md) · Churn propensity model: trained in MLflow, registered in Unity Catalog, used by the agents
- [`11_quality_drift.md`](11_quality_drift.md) · Quality drift monitor: judge scores, containment and cost vs baseline, with retrigger
- [`12_jobs_and_notebooks.md`](12_jobs_and_notebooks.md) · Jobs that ran, and the executed notebooks with their outputs
- [`13_genie_answers.md`](13_genie_answers.md) · Genie agent: answers to the certified questions, with the SQL it wrote and the rows it returned
- [`14_governance.md`](14_governance.md) · Governance: least-privilege grants, PII tags, column masks
- [`15_business_kpis.md`](15_business_kpis.md) · Business-case numbers, with the queries behind them
- [`16_unit_tests.md`](16_unit_tests.md) · Unit tests of the deterministic rules
