# Environment: what is deployed, where, at which commit

_Collected 2026-10-22 09:11 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

The workspace, the two Databricks Apps with their live deployment ids, and every bundle resource id.

Workspace `https://<your-workspace-host>` · collected by `you@example.com` · git commit `<commit>`


## Deployed apps

| app | url | compute | active deployment | deployed at |
|---|---|---|---|---|
| viewo-care-agent | https://<your-app-url> | ACTIVE | 01f1cde42b7a154bb527d96c8865c280 | 2026-10-22T06:45:29Z |
| viewo-bss-oss-mcp | https://<your-app-url> | ACTIVE | 01f1cde4266a129abf650a365b05b484 | 2026-10-22T06:45:20Z |

## Bundle resources (Databricks Asset Bundle `databricks.yml`)

| kind | resource | id |
|---|---|---|
| alerts | cost_anomaly | 9000000000000006 |
| alerts | quality_drift | 900000000000029 |
| alerts | retry_rate | 9000000000000007 |
| apps | bss_oss_mcp | viewo-bss-oss-mcp |
| apps | care_agent | viewo-care-agent |
| catalogs | viewo_care | viewo_care |
| dashboards | agentic_care_outcomes | 01f1cd79e1ad154ab2d3ad7cfb07cf62 |
| genie_spaces | care_revenue_assurance | 01f1cd7b7b1a1c4a9edb4b8a5fbb8ffa |
| jobs | viewo_care_benchmark | 900000000000002 |
| jobs | viewo_care_daily | 80000000000001 |
| jobs | viewo_demo_prepare | 900000000000011 |
| model_services | agent_planner_llm | viewo_care.ai.agent_planner_llm |
| model_services | billing_reasoning_llm | viewo_care.ai.billing_reasoning_llm |
| model_services | intent_llm | viewo_care.ai.intent_llm |
| model_services | orchestrator_llm | viewo_care.ai.orchestrator_llm |
| model_services | wifi_support_llm | viewo_care.ai.wifi_support_llm |
| pipelines | viewo_care_lakehouse | 00000000-0000-4000-8000-000000000009 |
| postgres_catalogs | viewo_care_lakebase | catalogs/viewo_care_lakebase |
| postgres_projects | viewo_care_pg | projects/viewo-care |
| postgres_synced_tables | billing_cdrs | synced_tables/viewo_care_lakebase.serving.billing_cdrs |
| postgres_synced_tables | billing_invoices | synced_tables/viewo_care_lakebase.serving.billing_invoices |
| postgres_synced_tables | churn_scores | synced_tables/viewo_care_lakebase.serving.churn_scores |
| postgres_synced_tables | customer_360 | synced_tables/viewo_care_lakebase.serving.customer_360 |
| postgres_synced_tables | router_status | synced_tables/viewo_care_lakebase.serving.router_status |
| schemas | ai | viewo_care.ai |
| schemas | bronze | viewo_care.bronze |
| schemas | gold | viewo_care.gold |
| schemas | governance | viewo_care.governance |
| schemas | observability | viewo_care.observability |
| schemas | ops | viewo_care.ops |
| schemas | raw | viewo_care.raw |
| schemas | silver | viewo_care.silver |
| vector_search_endpoints | viewo_care_search | viewo-care-search |
| vector_search_indexes | kb_chunks_index | viewo_care.ai.kb_chunks_index |
| volumes | artifacts | viewo_care.raw.artifacts |
| volumes | landing | viewo_care.raw.landing |
