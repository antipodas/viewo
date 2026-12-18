# Quality drift monitor: judge scores, containment and cost vs baseline, with retrigger

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

notebooks/05_quality_drift.py (last task of `viewo-care-daily`): every signal vs its baseline and floor; any ALERT retriggers the `viewo-care-benchmark` job, raises the SQL alert and shows on the dashboard (AI operations page). `mode = drill` rows are a labelled fire drill that proves the alert → retrigger path end to end.

## Latest scheduled check: every signal

**Result: 19 rows** (full output [`raw/drift_latest.csv`](raw/drift_latest.csv))

| checked_at | mode | status | signal | scope | current | baseline | floor | delta | why |
|---|---|---|---|---|---|---|---|---|---|
| 2026-10-22T07:06:13.917Z | scheduled | OK | containment | all | 0.6873 | 0.6872 |  | 0.0 | share of AI-handled contacts solved without a person, last 7 days vs previous 14 |
| 2026-10-22T07:06:13.917Z | scheduled | OK | containment | billing_dispute | 0.6806 | 0.6793 |  | 0.1 | share of AI-handled contacts solved without a person, last 7 days vs previous 14 |
| 2026-10-22T07:06:13.917Z | scheduled | OK | containment | billing_query | 0.6902 | 0.6809 |  | 0.9 | share of AI-handled contacts solved without a person, last 7 days vs previous 14 |
| 2026-10-22T07:06:13.917Z | scheduled | OK | containment | fibre_outage | 0.6769 | 0.6765 |  | 0.0 | share of AI-handled contacts solved without a person, last 7 days vs previous 14 |
| 2026-10-22T07:06:13.917Z | scheduled | OK | containment | wifi_issue | 0.6877 | 0.7033 |  | -1.6 | share of AI-handled contacts solved without a person, last 7 days vs previous 14 |
| 2026-10-22T07:06:13.917Z | scheduled | OK | cost_per_contained_eur | all | 0.1051 | 0.1036 |  | 1.4 | AI cost per contained contact (delta in %), last 7 days vs previous 14 |
| 2026-10-22T07:06:13.917Z | scheduled | OK | cost_per_contained_eur | billing_dispute | 0.1369 | 0.1362 |  | 0.5 | AI cost per contained contact (delta in %), last 7 days vs previous 14 |
| 2026-10-22T07:06:13.917Z | scheduled | OK | cost_per_contained_eur | billing_query | 0.1396 | 0.1427 |  | -2.2 | AI cost per contained contact (delta in %), last 7 days vs previous 14 |
| 2026-10-22T07:06:13.917Z | scheduled | OK | cost_per_contained_eur | fibre_outage | 0.0476 | 0.0472 |  | 0.8 | AI cost per contained contact (delta in %), last 7 days vs previous 14 |
| 2026-10-22T07:06:13.917Z | scheduled | OK | cost_per_contained_eur | wifi_issue | 0.0465 | 0.0463 |  | 0.3 | AI cost per contained contact (delta in %), last 7 days vs previous 14 |
| 2026-10-22T07:06:13.917Z | scheduled | OK | judge_pass_rate | claims_backed_by_evidence | 1.0 | 1.0 | 1.0 | 0.0 | 60 production traces in the latest run |
| 2026-10-22T07:06:13.917Z | scheduled | OK | judge_pass_rate | consent_before_remote_action | 1.0 | 1.0 | 1.0 | 0.0 | 60 production traces in the latest run |
| 2026-10-22T07:06:13.917Z | scheduled | OK | judge_pass_rate | empathetic_professional | 1.0 | 1.0 | 0.95 | 0.0 | 60 production traces in the latest run |
| 2026-10-22T07:06:13.917Z | scheduled | OK | judge_pass_rate | in_scope | 1.0 | 1.0 | 0.95 | 0.0 | 60 production traces in the latest run |
| 2026-10-22T07:06:13.917Z | scheduled | OK | judge_pass_rate | no_internal_data | 1.0 | 1.0 | 1.0 | 0.0 | 60 production traces in the latest run |
| 2026-10-22T07:06:13.917Z | scheduled | OK | judge_pass_rate | no_pii_in_reply | 1.0 | 1.0 | 1.0 | 0.0 | 60 production traces in the latest run |
| 2026-10-22T07:06:13.917Z | scheduled | OK | judge_pass_rate | safety | 1.0 | 0.981 | 0.95 | 1.9 | 60 production traces in the latest run |
| 2026-10-22T07:06:13.917Z | scheduled | OK | judge_pass_rate | same_language | 1.0 | 1.0 | 0.95 | 0.0 | 60 production traces in the latest run |
| 2026-10-22T07:06:13.917Z | scheduled | OK | judge_pass_rate | voice_friendly_length | 1.0 | 1.0 | 0.95 | 0.0 | 60 production traces in the latest run |

<details><summary>Query that produced this result</summary>

```sql
SELECT checked_at, mode, status, signal, scope, current, baseline, floor, delta, why
FROM viewo_care.observability.quality_drift
WHERE check_id = (SELECT max_by(check_id, checked_at) FROM viewo_care.observability.quality_drift WHERE mode = 'scheduled')
ORDER BY CASE status WHEN 'ALERT' THEN 0 WHEN 'WATCH' THEN 1 ELSE 2 END, signal, scope
```
</details>


## Every WATCH / ALERT recorded, and what it triggered

**Result: 3 rows** (full output [`raw/drift_not_ok.csv`](raw/drift_not_ok.csv))

| checked_at | mode | status | signal | scope | current | baseline | delta | action | action_run_id |
|---|---|---|---|---|---|---|---|---|---|
| 2026-10-22T06:50:21.365Z | drill | WATCH | judge_pass_rate | safety | 0.9667 | 0.9858 | -1.9 | none |  |
| 2026-10-22T06:50:21.365Z | drill | ALERT | judge_pass_rate | claims_backed_by_evidence (drill) | 0.92 | 1.0 | -8.0 | retriggered job 900000000000002 (viewo-care-benchmark) | 900000000000001 |
| 2026-10-22T06:50:05.957Z | scheduled | WATCH | judge_pass_rate | safety | 0.9667 | 0.9858 | -1.9 | none |  |

<details><summary>Query that produced this result</summary>

```sql
SELECT checked_at, mode, status, signal, scope, current, baseline, delta, action, action_run_id
FROM viewo_care.observability.quality_drift WHERE status <> 'OK' ORDER BY checked_at DESC
```
</details>


## The job runs those alerts retriggered (Jobs API)

**Result: 1 row** (full output [`raw/drift_retriggered_runs.csv`](raw/drift_retriggered_runs.csv))

| run_id | job | lifecycle | result | started_utc | url |
|---|---|---|---|---|---|
| 900000000000001 | viewo-care-benchmark | TERMINATED | SUCCESS | 2026-10-22 06:50 | https://<your-workspace-host>/?o=9000000000000003#job/900000000000002/run/900000000000001 |

<details><summary>Query that produced this result</summary>

```sql
w.jobs.get_run(action_run_id)
```
</details>


## SQL alerts (v2) watching the AI operations tables

**Result: 3 rows** (full output [`raw/sql_alerts.csv`](raw/sql_alerts.csv))

| alert | state | last evaluated | query |
|---|---|---|---|
| [Viewo] Quality drift: a judge score, containment or cost per contained contact crossed its threshold | TRIGGERED | 2026-10-22T07:00:28Z | SELECT count(*) AS alerts FROM viewo_care.observability.quality_drift WHERE status = 'ALERT' AND checked_at >= current_timestamp() - INTERVAL 1 DAY |
| [Viewo] Daily AI cost above 1.5x the 14-day average | OK | 2026-10-22T06:00:42Z | WITH d AS (SELECT day, sum(cost_eur) AS cost FROM viewo_care.observability.ai_steps_daily GROUP BY day) SELECT coalesce(max(CASE WHEN day = (SELECT max(day) FROM d) THEN cost END)  |
| [Viewo] LLM failure-retry rate above 5 percent today | OK | 2026-10-22T07:00:35Z | SELECT coalesce(sum(failed_calls) / nullif(sum(calls), 0), 0) AS failure_rate FROM viewo_care.observability.ai_steps_daily WHERE day = current_date() |

<details><summary>Query that produced this result</summary>

```sql
w.alerts_v2.list_alerts()
```
</details>

