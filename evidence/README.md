# Execution evidence

Everything here was produced by the **deployed** build and is committed as text. Each file starts with what the system returned  · 
result rows, transcripts, traces, judge verdicts, command output · and then shows the query or command that produced it.

| Folder | What it is |
|---|---|
| [`run_2026-10-22/`](run_2026-10-22/README.md) | **Latest full run** (`tools/collect_evidence.py`): 16 numbered files, one per area · pipeline, tables + Document AI, Lakebase + gateway, a full agent call with its traces, row-level security probe, traffic scenarios, Jailbreak probe, evaluation verdicts, churn model, quality drift, jobs + executed notebooks, Genie, governance, business KPIs, unit tests. Raw CSV / JSONL in `raw/`, executed notebooks (HTML with outputs) in `notebooks/` |
| [`history/run_2026-10-21/`](history/run_2026-10-21/SUMMARY.md) | The previous full run (before row-level security, the churn model and the drift monitor), converted to the same results-first format |
| [`history/first_deployment_2026-10-20/`](history/first_deployment_2026-10-20) | Verbatim evidence from the first deployment (torn down and redeployed from scratch on 2026-10-21; ids there no longer resolve): the data-quality defect the pipeline caught, judge calibration v1 → v5, gateway policy measurements, business case |

The claim → measured value → file map is [`../EVIDENCE.md`](../EVIDENCE.md). Re-run everything:
`DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python tools/collect_evidence.py` (or `--only <section> …`).
