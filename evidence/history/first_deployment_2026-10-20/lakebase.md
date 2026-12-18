> **Historical evidence — first deployment (2026-10-20 → 2026-10-21), pasted verbatim from that run.** That workspace deployment was torn down and redeployed from scratch on 2026-10-21, so ids and URLs below no longer resolve; at the time the golden customer was called Sarah and identity was PIN-only. **Current, re-collected evidence of the running build: [`evidence/run_2026-10-22/README.md`](../../run_2026-10-22/README.md).**

# Lakebase · execution evidence

Project `viewo-care` (Postgres 17, autoscaling 0.5–2 CU), registered in UC as catalog `viewo_care_lakebase`.

## Synced tables (gold → Postgres `serving` schema)
```
serving.customer_360 SYNCED_TABLE_ONLINE_NO_PENDING_UPDATE last sync 2026-10-20T15:51:58.593369Z
serving.billing_invoices SYNCED_TABLE_ONLINE_NO_PENDING_UPDATE last sync 2026-10-20T14:02:41.154294Z
serving.billing_cdrs SYNCED_TABLE_ONLINE_NO_PENDING_UPDATE last sync 2026-10-20T15:52:03.581558Z
serving.router_status SYNCED_TABLE_ONLINE_NO_PENDING_UPDATE last sync 2026-10-20T15:51:57.795894Z
```

## Lookup latency measured inside the MCP server (`lakebase_ms` on every tool result)

From the deployed app, golden call (see `e2e_conversation.md`):
```
- Lakebase lookups: n=1, median 5.7 ms, max 5.7 ms
- Lakebase lookups: n=11, median 5.4 ms, max 656.2 ms
- Lakebase lookups: n=1, median 6.1 ms, max 6.1 ms
```
For comparison, the same lookups through a serverless SQL warehouse took ~1–2 s each in an earlier prototype — a voice turn makes 11+ of them.

## Operational writes streamed back to Unity Catalog by Lakehouse Sync (`viewo_care.ops.lb_*_history`)
```
t,changes,last_change
lb_billing_claims_history,9,2026-10-20T15:47:34.283
lb_tech_tickets_history,5,2026-10-20T15:46:56.808
lb_conversations_history,69,2026-10-20T15:48:02.969
lb_agent_steps_history,382,2026-10-20T15:48:02.965
lb_sessions_history,113,2026-10-20T15:48:02.950

claim_id,customer_id,invoice_id,amount_eur,status,created_by_agent,created_at
CLM-6F3D8F0F,CUST-004217,INV-202609-004217,0.55,approved_auto_refund,billing_agent,2026-10-20T15:47:34.282Z
CLM-E9E7C13F,CUST-004217,INV-202609-004217,0.55,approved_auto_refund,billing_agent,2026-10-20T15:47:16.717Z
CLM-69735422,CUST-004217,INV-202609-004217,0.55,approved_auto_refund,billing_agent,2026-10-20T15:44:54.840Z
CLM-A96F1327,CUST-004217,INV-202609-004217,0.55,approved_auto_refund,billing_agent,2026-10-20T15:44:30.269Z
CLM-6D3B1631,CUST-004217,INV-202609-004217,0.55,approved_auto_refund,billing_agent,2026-10-20T15:44:04.487Z

conversation_id,primary_intent,resolution,turns,ai_cost_eur,refunded_eur,truck_roll_avoided
conv-20261020-154759-966c1a,,in_progress,1,0.002754,0.00,false
conv-20261020-154756-0a1478,,in_progress,1,0.002253,0.00,false
conv-20261020-154753-136a17,,in_progress,1,0.002442,0.00,false
conv-20261020-154737-ee1b3d,wifi_issue,contained,3,0.020894,0.00,false
conv-20261020-154718-921e52,billing_query,contained,2,0.038659,0.55,false
conv-20261020-154658-7a1889,billing_query,contained,3,0.040434,0.55,false
conv-20261020-154639-2ee24c,billing_query,in_progress,3,0.026332,0.00,true
conv-20261020-154519-c6a49a,,in_progress,1,0.002799,0.00,false
conv-20261020-154517-24ea73,,in_progress,1,0.002357,0.00,false
conv-20261020-154514-89264f,,in_progress,1,0.002208,0.00,false
```
