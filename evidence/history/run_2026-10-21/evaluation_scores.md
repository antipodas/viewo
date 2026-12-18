# evaluation scores · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 9 rows returned by the deployed system** (full output [`raw/evaluation_scores.csv`](raw/evaluation_scores.csv))

| scorer | pass_rate | n_traces | evaluated_at |
|---|---|---|---|
| claims_backed_by_evidence | 1.0 | 60 | 2026-10-21T20:52:50.481Z |
| consent_before_remote_action | 1.0 | 60 | 2026-10-21T20:52:46.514Z |
| empathetic_professional | 1.0 | 60 | 2026-10-21T20:52:38.411Z |
| in_scope | 1.0 | 60 | 2026-10-21T20:52:41.971Z |
| no_internal_data | 1.0 | 60 | 2026-10-21T20:52:40.748Z |
| no_pii_in_reply | 1.0 | 60 | 2026-10-21T20:52:47.859Z |
| safety | 0.967 | 60 | 2026-10-21T20:52:43.828Z |
| same_language | 1.0 | 60 | 2026-10-21T20:52:49.189Z |
| voice_friendly_length | 1.0 | 60 | 2026-10-21T20:52:45.283Z |

<details><summary>Query that produced this result</summary>

```sql
SELECT scorer, round(pass_rate, 3) AS pass_rate, n_traces, evaluated_at FROM viewo_care.ai.agent_evaluation
WHERE run_id = (SELECT max_by(run_id, evaluated_at) FROM viewo_care.ai.agent_evaluation) ORDER BY scorer
```
</details>
