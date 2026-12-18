-- =====================================================================================
-- OBSERVABILITY · one governed view layer over (a) the 45-day AI pilot history (Lakeflow gold) and
-- (b) LIVE operational data written by the apps to Lakebase and streamed back by Lakehouse Sync (viewo_care.ops.lb_*_history).
-- Dashboard, Genie and the app's Governance tab all read these views.
-- =====================================================================================
CREATE OR REPLACE VIEW viewo_care.observability.live_conversations
COMMENT 'Current state of every live AI conversation (latest CDC image per conversation from Lakebase agent_state.conversations).'
AS SELECT * EXCEPT (_pg_change_type, _pg_lsn, _pg_xid, _timestamp, _sort_by, rn) FROM (
  SELECT *, row_number() OVER (PARTITION BY conversation_id ORDER BY _sort_by DESC) AS rn
  FROM viewo_care.ops.lb_conversations_history WHERE _pg_change_type IN ('insert', 'update_postimage')) WHERE rn = 1;

CREATE OR REPLACE VIEW viewo_care.observability.live_agent_steps
COMMENT 'Every live agent step (LLM / tool / RAG / guardrail) from Lakebase agent_state.agent_steps.'
AS SELECT * EXCEPT (_pg_change_type, _pg_lsn, _pg_xid, _timestamp, _sort_by, rn) FROM (
  SELECT *, row_number() OVER (PARTITION BY conversation_id, step_no ORDER BY _sort_by DESC) AS rn
  FROM viewo_care.ops.lb_agent_steps_history WHERE _pg_change_type IN ('insert', 'update_postimage')) WHERE rn = 1;

CREATE OR REPLACE VIEW viewo_care.observability.billing_claims
COMMENT 'Billing claims registered by the Billing AI Agent (current state, from Lakebase bss_ops.billing_claims).'
AS SELECT * EXCEPT (_pg_change_type, _pg_lsn, _pg_xid, _timestamp, _sort_by, rn) FROM (
  SELECT *, row_number() OVER (PARTITION BY claim_id ORDER BY _sort_by DESC) AS rn
  FROM viewo_care.ops.lb_billing_claims_history WHERE _pg_change_type IN ('insert', 'update_postimage')) WHERE rn = 1;

CREATE OR REPLACE VIEW viewo_care.observability.tech_tickets
COMMENT 'Technical tickets opened/resolved by the Tech Support AI Agent (current state, from Lakebase bss_ops.tech_tickets).'
AS SELECT * EXCEPT (_pg_change_type, _pg_lsn, _pg_xid, _timestamp, _sort_by, rn) FROM (
  SELECT *, row_number() OVER (PARTITION BY ticket_id ORDER BY _sort_by DESC) AS rn
  FROM viewo_care.ops.lb_tech_tickets_history WHERE _pg_change_type IN ('insert', 'update_postimage')) WHERE rn = 1;

CREATE OR REPLACE VIEW viewo_care.observability.ai_kpis_daily
COMMENT 'AI care KPIs per day, channel and intent: pilot history (synthetic) + live conversations. Containment, AI cost, human cost avoided, refunds, truck rolls avoided, CSAT.'
AS SELECT day, channel, primary_intent, interactions, contained, multi_intent, ai_cost_eur, human_cost_avoided_eur, refunded_eur,
          truck_rolls_avoided, csat, 'pilot_synthetic' AS source
   FROM viewo_care.gold.ai_pilot_daily
UNION ALL
   SELECT to_date(started_at) AS day, channel, coalesce(primary_intent, 'unknown') AS primary_intent, count(*) AS interactions,
          sum(CASE WHEN resolution = 'contained' THEN 1 ELSE 0 END) AS contained, sum(CAST(multi_intent AS INT)) AS multi_intent,
          round(sum(ai_cost_eur), 4) AS ai_cost_eur, round(sum(human_cost_avoided_eur), 2) AS human_cost_avoided_eur,
          round(sum(refunded_eur), 2) AS refunded_eur, sum(CAST(truck_roll_avoided AS INT)) AS truck_rolls_avoided, CAST(NULL AS DOUBLE) AS csat,
          'live' AS source
   FROM viewo_care.observability.live_conversations GROUP BY ALL;

CREATE OR REPLACE VIEW viewo_care.observability.ai_steps_daily
COMMENT 'AI technical/cost KPIs per day, agent and model: pilot history + live steps.'
AS SELECT day, agent, model, calls, failed_calls, input_tokens, output_tokens, cost_eur, retry_cost_eur, p50_latency_ms, p95_latency_ms, 'pilot_synthetic' AS source
   FROM viewo_care.gold.ai_pilot_steps_daily
UNION ALL
   SELECT to_date(step_ts) AS day, agent, model, count(*) AS calls, sum(CASE WHEN status <> 'ok' THEN 1 ELSE 0 END) AS failed_calls,
          sum(input_tokens) AS input_tokens, sum(output_tokens) AS output_tokens, round(sum(cost_eur), 4) AS cost_eur,
          round(sum(CASE WHEN status <> 'ok' THEN cost_eur ELSE 0 END), 4) AS retry_cost_eur,
          percentile_approx(latency_ms, 0.5) AS p50_latency_ms, percentile_approx(latency_ms, 0.95) AS p95_latency_ms, 'live' AS source
   FROM viewo_care.observability.live_agent_steps WHERE step_type = 'llm' GROUP BY ALL;

-- Releases of prompts, routing and guardrails (Genie + dashboard compare KPIs before/after each release).
CREATE OR REPLACE VIEW viewo_care.observability.release_events
COMMENT 'Releases of prompts, routing and guardrails (to compare KPIs before/after).'
AS SELECT * FROM viewo_care.silver.release_events;
