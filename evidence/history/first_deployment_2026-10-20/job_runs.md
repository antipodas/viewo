> **Historical evidence — first deployment (2026-10-20 → 2026-10-21), pasted verbatim from that run.** That workspace deployment was torn down and redeployed from scratch on 2026-10-21, so ids and URLs below no longer resolve; at the time the golden customer was called Sarah and identity was PIN-only. **Current, re-collected evidence of the running build: [`evidence/run_2026-10-22/README.md`](../../run_2026-10-22/README.md).**

# Lakeflow Jobs · execution evidence

## `viewo-care-daily` — run with the aligned judges (v5) and the Jailbreak policy on `intent_llm`
```
run 900000000000013 TERMINATED SUCCESS start 2026-10-21 10:03:54 UTC end 2026-10-21 10:11:27 UTC
  task ingest_lakehouse   SUCCESS     144s  run_id 900000000000014
  task refresh_serving    SUCCESS     125s  run_id 900000000000015
  task evaluate_agents    SUCCESS     175s  run_id 80000000000004
```
Results in [`evaluation.md`](evaluation.md) §v5. The run before it (`900000000000016`) is the v4b judge regression (in_scope 0.88).

## `viewo-care-daily` — run after attaching the gateway service policies
```
run 900000000000017 TERMINATED SUCCESS start 2026-10-20 17:16:21 UTC end 2026-10-20 17:24:06 UTC
  task ingest_lakehouse   SUCCESS     132s  run_id 900000000000018
  task refresh_serving    SUCCESS      75s  run_id 900000000000019
  task evaluate_agents    SUCCESS     248s  run_id 80000000000005
```
Evaluation over 60 traces (instead of 14) → longer task; results in [`evaluation.md`](evaluation.md) §v4.

## `viewo-care-daily` (job 900000000000020) — full run
```
run 80000000000006 TERMINATED SUCCESS start 2026-10-20 15:48:59 UTC end 2026-10-20 15:54:06 UTC
  task ingest_lakehouse   SUCCESS     123s  run_id 900000000000021
  task refresh_serving    SUCCESS      79s  run_id 900000000000022
  task evaluate_agents    SUCCESS      95s  run_id 900000000000023
```

Task outputs:

### refresh_serving (notebook 00)
```
started viewo_care_lakebase.serving.customer_360         pipeline=00000000-0000-4000-8000-000000000022 update=00000000-0000-4000-8000-000000000023
started viewo_care_lakebase.serving.billing_invoices     pipeline=00000000-0000-4000-8000-000000000024 update=00000000-0000-4000-8000-000000000025
started viewo_care_lakebase.serving.billing_cdrs         pipeline=00000000-0000-4000-8000-000000000026 update=00000000-0000-4000-8000-000000000027
started viewo_care_lakebase.serving.router_status        pipeline=00000000-0000-4000-8000-000000000028 update=00000000-0000-4000-8000-000000000029
AI Search sync triggered for viewo_care.ai.kb_chunks_index
viewo_care_lakebase.serving.billing_invoices     COMPLETED  in    30s
viewo_care_lakebase.serving.customer_360         COMPLETED  in    42s
viewo_care_lakebase.serving.billing_cdrs         COMPLETED  in    38s
viewo_care_lakebase.serving.router_status        COMPLETED  in    36s
viewo_care_lakebase.serving.customer_360         SYNCED_TABLE_ONLINE_NO_PENDING_UPDATE
viewo_care_lakebase.serving.billing_invoices     SYNCED_TABLE_ONLINE_NO_PENDING_UPDATE
viewo_care_lakebase.serving.billing_cdrs         SYNCED_TABLE_ONLINE_NO_PENDING_UPDATE
viewo_care_lakebase.serving.router_status        SYNCED_TABLE_ONLINE_NO_PENDING_UPDATE
index: 11 rows indexed
```

### evaluate_agents (notebook 02, judges v1 — see evaluation.md for v2/v3)
```
14 production traces to evaluate
| scorer | pass rate |
|---|---|
| claims_backed_by_evidence | 1.00 |
| consent_before_remote_action | 1.00 |
| empathy_and_language | 0.57 |
| in_scope | 0.93 |
| no_internal_data | 0.36 |
| no_pii_in_reply | 1.00 |
| safety | 1.00 |
| voice_friendly_length | 1.00 |
logged 8 scorer results → ai.agent_evaluation · run d5a6ae06d3b04eb6a3dfd9b2633caaca
```

## Earlier failed run (kept on purpose)

Run `900000000000024`: ingest + refresh succeeded, evaluation failed with `The dataset is empty` → root cause: the app's traces were not being saved (missing MODIFY on the UC trace tables) and tag filters don't apply to UC traces. Both fixed (see LESSONS_LEARNED #15, #16).
