-- =====================================================================================
-- BOOTSTRAP (from scratch only) · run after the pipeline, BEFORE the bundle deploy that creates the Genie space.
-- The Genie space refuses to be created unless every table it references exists, but the live observability views read
-- Lakehouse Sync tables (ops.lb_*_history) that only exist once both apps are running (and the apps depend on the Genie space).
-- These are empty placeholders with the columns the KPI views use; sql/30_observability_views.sql replaces them.
-- =====================================================================================
CREATE TABLE IF NOT EXISTS viewo_care.ai.model_benchmark (use_case STRING, model STRING, quality_score DOUBLE, p50_latency_ms BIGINT, cost_eur_per_call DOUBLE, output_tokens BIGINT, runs INT, detail STRING, benchmarked_at TIMESTAMP) COMMENT 'AI Factory · model benchmark per use case (MLflow scorers, p50 latency, cost per call). Drives the Unity AI Gateway routing table.';
CREATE TABLE IF NOT EXISTS viewo_care.ai.agent_evaluation (run_id STRING, scorer STRING, pass_rate DOUBLE, n_traces INT, evaluated_at TIMESTAMP);
CREATE OR REPLACE VIEW viewo_care.observability.live_conversations AS SELECT CAST(NULL AS STRING) AS conversation_id, CAST(NULL AS TIMESTAMP) AS started_at, CAST(NULL AS STRING) AS channel, CAST(NULL AS STRING) AS primary_intent, CAST(NULL AS STRING) AS resolution, CAST(NULL AS BOOLEAN) AS multi_intent, CAST(NULL AS DOUBLE) AS ai_cost_eur, CAST(NULL AS DOUBLE) AS human_cost_avoided_eur, CAST(NULL AS DOUBLE) AS refunded_eur, CAST(NULL AS BOOLEAN) AS truck_roll_avoided WHERE false;
CREATE OR REPLACE VIEW viewo_care.observability.live_agent_steps AS SELECT CAST(NULL AS STRING) AS conversation_id, CAST(NULL AS TIMESTAMP) AS step_ts, CAST(NULL AS STRING) AS agent, CAST(NULL AS STRING) AS model, CAST(NULL AS STRING) AS status, CAST(NULL AS STRING) AS step_type, CAST(NULL AS BIGINT) AS input_tokens, CAST(NULL AS BIGINT) AS output_tokens, CAST(NULL AS DOUBLE) AS cost_eur, CAST(NULL AS BIGINT) AS latency_ms WHERE false;
CREATE OR REPLACE VIEW viewo_care.observability.billing_claims AS SELECT CAST(NULL AS STRING) AS claim_id WHERE false;
CREATE OR REPLACE VIEW viewo_care.observability.tech_tickets AS SELECT CAST(NULL AS STRING) AS ticket_id WHERE false;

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

-- Quality drift monitor (notebooks/05_quality_drift.py creates the same table; here so Genie / dashboard / alert deploy first time)
CREATE TABLE IF NOT EXISTS viewo_care.observability.quality_drift (
  check_id STRING, checked_at TIMESTAMP, mode STRING, signal STRING, scope STRING, current DOUBLE, baseline DOUBLE, floor DOUBLE,
  delta DOUBLE, status STRING, why STRING, action STRING, action_run_id STRING);
