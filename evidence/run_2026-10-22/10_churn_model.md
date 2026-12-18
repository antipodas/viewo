# Churn propensity model: trained in MLflow, registered in Unity Catalog, used by the agents

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

notebooks/04_churn_model.py: point-in-time features as of 60 days ago → label = asked to switch operator in the next 60 days (silver.switch_requests) → two candidates logged in MLflow → gate → UC model `viewo_care.ai.churn_propensity` alias `champion` → batch scores in `ai.churn_scores` → Lakebase → the orchestrator's retention rule (see the `high_churn_risk_overcharged` scenario in [07_traffic_scenarios.md](07_traffic_scenarios.md)).

## MLflow training runs (experiment viewo-care-agents)

**Result: 6 rows** (full output [`raw/churn_mlflow_runs.csv`](raw/churn_mlflow_runs.csv))

| run_id | candidate | features_as_of | holdout_auc | holdout_pr_auc | top_decile_lift | base_rate | n_train | started_utc |
|---|---|---|---|---|---|---|---|---|
| d7b38fbd7bef490f8878398fed149800 | gradient_boosting | 2026-08-21 | 0.7631 | 0.2928 | 3.49 | 0.0932 | 7496 | 2026-10-22 06:56 |
| 9e4868c4ad764bd9bdac418149a85347 | logistic_regression | 2026-08-21 | 0.7739 | 0.2998 | 3.53 | 0.0932 | 7496 | 2026-10-22 06:56 |
| 3f227a3a28964ee1a0cdd03817f46428 | gradient_boosting | 2026-08-21 | 0.7631 | 0.2928 | 3.49 | 0.0932 | 7496 | 2026-10-22 06:41 |
| 904d047ecb0c474e893974e270c63652 | logistic_regression | 2026-08-21 | 0.7739 | 0.2998 | 3.53 | 0.0932 | 7496 | 2026-10-22 06:40 |
| e95bcd0265af4314be638805f5d25669 | gradient_boosting | 2026-08-21 | 0.7553 | 0.2965 | 3.49 | 0.0932 | 7496 | 2026-10-22 06:39 |
| ebc1af5f07734efa97977a9781febc2f | logistic_regression | 2026-08-21 | 0.7743 | 0.3026 | 3.45 | 0.0932 | 7496 | 2026-10-22 06:39 |

<details><summary>Query that produced this result</summary>

```sql
MlflowClient().search_runs(['9000000000000001'], "tags.use_case = 'churn_propensity'")
```
</details>


## Unity Catalog registered model `viewo_care.ai.churn_propensity`: versions and aliases

**Result: 3 rows** (full output [`raw/churn_uc_versions.csv`](raw/churn_uc_versions.csv))

| version | alias | status | run_id | created_utc |
|---|---|---|---|---|
| 1 |  | READY | ebc1af5f07734efa97977a9781febc2f | 2026-10-22 06:39 |
| 2 |  | READY | 904d047ecb0c474e893974e270c63652 | 2026-10-22 06:41 |
| 3 | champion | READY | 9e4868c4ad764bd9bdac418149a85347 | 2026-10-22 06:56 |

<details><summary>Query that produced this result</summary>

```sql
w.registered_models.get('viewo_care.ai.churn_propensity', include_aliases=True); w.model_versions.list(...)
```
</details>


## Gate decision and scoring summary per run (ai.churn_model_runs)

**Result: 3 rows** (full output [`raw/churn_model_runs.csv`](raw/churn_model_runs.csv))

| scored_at | model_version | algorithm | holdout_auc | holdout_pr_auc | top_decile_lift | promoted | customers_scored | high_risk | medium_risk |
|---|---|---|---|---|---|---|---|---|---|
| 2026-10-22T06:40:31.049Z | 1 | logistic_regression | 0.7743 | 0.3026 | 3.446 | true | 9995 | 3167 | 3508 |
| 2026-10-22T06:42:05.493Z | 2 | logistic_regression | 0.7739 | 0.2998 | 3.532 | true | 9995 | 683 | 1668 |
| 2026-10-22T06:56:46.220Z | 3 | logistic_regression | 0.7739 | 0.2998 | 3.532 | true | 9995 | 683 | 1668 |

<details><summary>Query that produced this result</summary>

```sql
SELECT * FROM viewo_care.ai.churn_model_runs ORDER BY scored_at
```
</details>


## Today's scores by risk band, and how many of each band were over-charged by the legacy rating code

**Result: 3 rows** (full output [`raw/churn_scores_by_band.csv`](raw/churn_scores_by_band.csv))

| risk_band | model_version | customers | avg_risk | overcharged |
|---|---|---|---|---|
| high | 3 | 683 | 0.386 | 14 |
| medium | 3 | 1668 | 0.1708 | 34 |
| low | 3 | 7644 | 0.0463 | 129 |

<details><summary>Query that produced this result</summary>

```sql
SELECT s.risk_band, s.model_version, count(*) AS customers, round(avg(s.churn_risk), 4) AS avg_risk, count(f.customer_id) AS overcharged
FROM viewo_care.ai.churn_scores s LEFT JOIN viewo_care.gold.revenue_assurance_findings f ON f.customer_id = s.customer_id
GROUP BY ALL ORDER BY avg_risk DESC
```
</details>


## Highest-risk customers with the drivers the agents see

**Result: 10 rows** (full output [`raw/churn_top_customers.csv`](raw/churn_top_customers.csv))

| customer_id | churn_risk | risk_band | top_drivers | model_version | scored_as_of |
|---|---|---|---|---|---|
| CUST-009021 | 0.9607 | high | ["cancellation_90d", "unresolved_90d", "low_csat_90d"] | 3 | 2026-10-20 |
| CUST-005615 | 0.9237 | high | ["cancellation_90d", "tenure_months", "nps_last"] | 3 | 2026-10-20 |
| CUST-002455 | 0.8927 | high | ["cancellation_90d", "nps_last", "low_csat_90d"] | 3 | 2026-10-20 |
| CUST-000623 | 0.863 | high | ["cancellation_90d", "unresolved_90d", "low_csat_90d"] | 3 | 2026-10-20 |
| CUST-000832 | 0.852 | high | ["nps_last", "unresolved_90d", "low_csat_90d"] | 3 | 2026-10-20 |
| CUST-000342 | 0.8442 | high | ["cancellation_90d", "nps_last", "tenure_months"] | 3 | 2026-10-20 |
| CUST-004747 | 0.8145 | high | ["cancellation_90d", "nps_last", "tenure_months"] | 3 | 2026-10-20 |
| CUST-007386 | 0.8099 | high | ["cancellation_90d", "nps_last", "tenure_months"] | 3 | 2026-10-20 |
| CUST-009100 | 0.7936 | high | ["nps_last", "faults_90d", "tenure_months"] | 3 | 2026-10-20 |
| CUST-005210 | 0.7823 | high | ["cancellation_90d", "nps_last", "unresolved_90d"] | 3 | 2026-10-20 |

<details><summary>Query that produced this result</summary>

```sql
SELECT customer_id, churn_risk, risk_band, top_drivers, model_version, scored_as_of FROM viewo_care.ai.churn_scores ORDER BY churn_risk DESC LIMIT 10
```
</details>


## Retention follow-ups booked by the agents (Lakebase bss_ops → Lakehouse Sync → UC)

**Result: 3 rows** (full output [`raw/churn_retention_followups.csv`](raw/churn_retention_followups.csv))

| followup_id | customer_id | churn_risk | model_version | drivers | reason | conversation_id | _pg_change_type | _timestamp |
|---|---|---|---|---|---|---|---|---|
| RET-16594E52 | CUST-006428 | 0.5695 | 2 | ["cancellation_90d", "nps_last", "tenure_months"] | High churn risk (57%) after a service failure in this call (refund €2.79, engineer visit avoided: no) | conv-20261022-064733-2b2794 | insert | 2026-10-22T06:48:03.240 |
| RET-16594E52 | CUST-006428 | 0.5695 | 2 | ["cancellation_90d", "nps_last", "tenure_months"] | High churn risk (57%) after a service failure in this call (refund €2.79, engineer visit avoided: no) | conv-20261022-064733-2b2794 | delete | 2026-10-22T07:11:41.827 |
| RET-CCB009EE | CUST-006428 | 0.5695 | 3 | ["cancellation_90d", "nps_last", "tenure_months"] | High churn risk (57%) after a service failure in this call (refund €2.79, engineer visit avoided: no) | conv-20261022-071715-4f2cf7 | insert | 2026-10-22T07:17:44.688 |

<details><summary>Query that produced this result</summary>

```sql
SELECT followup_id, customer_id, churn_risk, model_version, drivers, reason, conversation_id, _pg_change_type, _timestamp
FROM viewo_care.ops.lb_retention_followups_history ORDER BY _timestamp
```
</details>

