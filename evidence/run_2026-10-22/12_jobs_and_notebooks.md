# Jobs that ran, and the executed notebooks with their outputs

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

Recent runs of the three jobs (Jobs API) and, for each notebook task that succeeded, the run exported as HTML with its cell outputs.

## Job runs

**Result: 11 rows** (full output [`raw/job_runs.csv`](raw/job_runs.csv))

| job | run_id | lifecycle | result | started_utc | seconds | tasks |
|---|---|---|---|---|---|---|
| viewo-care-daily | 80000000000007 | TERMINATED | SUCCESS | 2026-10-22 07:19 | 414 | evaluate_agents=SUCCESS · churn_model=DISABLED · quality_drift=DISABLED · ingest_lakehouse=DISABLED · refresh_serving=DISABLED |
| viewo-care-daily | 900000000000030 | TERMINATED | SUCCESS | 2026-10-22 06:51 | 860 | evaluate_agents=SUCCESS · churn_model=SUCCESS · quality_drift=SUCCESS · ingest_lakehouse=SUCCESS · refresh_serving=SUCCESS |
| viewo-care-daily | 9000000000000002 | TERMINATED | SUCCESS | 2026-10-21 20:50 | 194 | evaluate_agents=SUCCESS · ingest_lakehouse=DISABLED · refresh_serving=DISABLED |
| viewo-care-daily | 9000000000000004 | TERMINATED | SUCCESS | 2026-10-21 19:20 | 311 | evaluate_agents=FAILED · evaluate_agents=SUCCESS · ingest_lakehouse=DISABLED · refresh_serving=DISABLED |
| viewo-care-daily | 900000000000003 | TERMINATED | SUCCESS | 2026-10-21 19:13 | 81 | evaluate_agents=DISABLED · ingest_lakehouse=DISABLED · refresh_serving=SUCCESS |
| viewo-care-daily | 900000000000004 | TERMINATED | SUCCESS | 2026-10-21 18:53 | 148 | evaluate_agents=SUCCESS · ingest_lakehouse=DISABLED · refresh_serving=DISABLED |
| viewo-care-daily | 900000000000005 | INTERNAL_ERROR | FAILED | 2026-10-21 18:39 | 291 | evaluate_agents=FAILED · evaluate_agents=FAILED · ingest_lakehouse=SUCCESS · refresh_serving=SUCCESS |
| viewo-care-benchmark | 900000000000001 | TERMINATED | SUCCESS | 2026-10-22 06:50 | 1435 | benchmark_models=SUCCESS |
| viewo-care-benchmark | 900000000000006 | TERMINATED | SUCCESS | 2026-10-21 18:39 | 418 | benchmark_models=SUCCESS |
| viewo-care-benchmark | 9000000000000005 | INTERNAL_ERROR | FAILED | 2026-10-21 18:11 | 235 | benchmark_models=FAILED · benchmark_models=FAILED |
| viewo-demo-prepare | 900000000000031 | TERMINATED | SUCCESS | 2026-10-22 07:06 | 241 | prepare_network_data=SUCCESS · refresh_serving=SUCCESS |

<details><summary>Query that produced this result</summary>

```sql
w.jobs.list_runs(job_id, expand_tasks=True)
```
</details>


## Executed notebooks exported with their outputs (Jobs API `export-run`, open in a browser)

- [`notebooks/evaluate_agents_run_9000000000000009.html`](notebooks/evaluate_agents_run_9000000000000009.html) — task `evaluate_agents`, run `9000000000000009`
- [`notebooks/churn_model_run_9000000000000010.html`](notebooks/churn_model_run_9000000000000010.html) — task `churn_model`, run `9000000000000010`
- [`notebooks/quality_drift_run_900000000000032.html`](notebooks/quality_drift_run_900000000000032.html) — task `quality_drift`, run `900000000000032`
- [`notebooks/refresh_serving_run_80000000000008.html`](notebooks/refresh_serving_run_80000000000008.html) — task `refresh_serving`, run `80000000000008`
- [`notebooks/benchmark_models_run_900000000000033.html`](notebooks/benchmark_models_run_900000000000033.html) — task `benchmark_models`, run `900000000000033`
- [`notebooks/prepare_network_data_run_900000000000034.html`](notebooks/prepare_network_data_run_900000000000034.html) — task `prepare_network_data`, run `900000000000034`
