-- =====================================================================================
-- AI FACTORY · governed registries in Unity Catalog (viewo_care.ai)
-- Agent Registry (with A2A Agent Cards), Tool Registry, model routing policy, model prices, prompt registry.
-- The orchestrator discovers specialists from agent_registry by intent: adding an agent = adding a row.
-- =====================================================================================
CREATE OR REPLACE TABLE viewo_care.ai.agent_registry (
  agent_id STRING, name STRING, description STRING, version STRING, status STRING, owner STRING, domain STRING,
  skills ARRAY<STRING>, handles_intents ARRAY<STRING>, planner_model_service STRING, specialist_model_service STRING,
  tools ARRAY<STRING>, knowledge_sources ARRAY<STRING>, guardrails ARRAY<STRING>, agent_card STRING, registered_at TIMESTAMP
) COMMENT 'AI Factory · Agent Registry. One row per agent version with its A2A Agent Card (JSON).';

INSERT OVERWRITE viewo_care.ai.agent_registry
SELECT agent_id, name, description, version, status, owner, domain, skills, handles_intents, planner_model_service,
       specialist_model_service, tools, knowledge_sources, guardrails,
       to_json(named_struct(
         'protocolVersion', '0.3.0', 'name', name, 'description', description, 'version', version,
         'url', concat('agent://viewo-care/', agent_id),
         'provider', named_struct('organization', 'Viewo Telecom (fictional)', 'url', 'https://viewo.example'),
         'capabilities', named_struct('streaming', true, 'pushNotifications', false, 'stateTransitionHistory', true),
         'defaultInputModes', array('text/plain', 'application/json'), 'defaultOutputModes', array('application/json'),
         'skills', transform(skills, s -> named_struct('id', s, 'name', s, 'tags', array(domain))))) AS agent_card,
       current_timestamp()
FROM VALUES
  ('orchestrator', 'AI Agents Orchestrator',
   'Receives the customer interaction on any channel, detects intents and sentiment, runs deterministic identity verification, discovers and coordinates specialist agents and composes a personalised reply.',
   '1.2.0', 'production', 'Care AI Platform', 'orchestration',
   array('intent_detection', 'sentiment_analysis', 'identity_verification', 'agent_discovery', 'multi_agent_coordination', 'response_composition',
         'retention_followup'),
   array('*'), 'viewo_care.ai.intent_llm', 'viewo_care.ai.orchestrator_llm',
   array('crm_identify_by_national_id', 'crm_verify_identity', 'crm_get_customer_profile', 'crm_create_retention_followup'), array(),
   array('mandatory identity verification', 'never reveal PII', 'handover to a human on persistent very negative sentiment',
         'loyalty callback only for model-rated high churn risk after a service failure, never mentioned to the customer')),
  ('billing_agent', 'Billing AI Agent',
   'Analyses bills, compares periods, explains differences, detects wrong charges by crossing CDRs with the tariff and registers claims in the BSS.',
   '1.1.0', 'production', 'BSS AI', 'billing',
   array('invoice_comparison', 'charge_explanation', 'wrong_charge_detection', 'billing_claim_registration'),
   array('billing_query', 'billing_dispute'), 'viewo_care.ai.agent_planner_llm', 'viewo_care.ai.billing_reasoning_llm',
   array('bss_get_invoices', 'bss_get_invoice_lines', 'bss_get_call_detail_records', 'bss_get_price_changes', 'bss_get_tariff_plan', 'bss_create_billing_claim'),
   array('viewo_care.gold.billing_invoices', 'viewo_care.silver.invoice_documents'),
   array('claims > EUR 50 require human approval', 'only claim charges backed by CDR/tariff evidence')),
  ('tech_support_agent', 'Technical Support AI Agent',
   'Diagnoses WiFi/fibre issues with OSS telemetry, area incidents and known issues; uses RAG over support manuals and executes remote actions with consent.',
   '1.1.0', 'production', 'OSS AI', 'tech_support',
   array('router_diagnostics', 'network_incident_check', 'rag_troubleshooting', 'remote_actions', 'ticketing'),
   array('wifi_issue', 'fibre_outage', 'tv_issue'), 'viewo_care.ai.agent_planner_llm', 'viewo_care.ai.wifi_support_llm',
   array('oss_get_router_status', 'oss_check_network_incidents', 'oss_get_known_issues', 'oss_remote_reboot_router', 'oss_open_tech_ticket', 'kb_search'),
   array('viewo_care.ai.kb_chunks_index'),
   array('remote actions only with explicit consent', 'never recommend a factory reset without warning')),
  ('retention_agent', 'Sales & Retention AI Agent', 'Next-best-offer and churn-risk handling (registered, not active in this release).',
   '0.4.0', 'staging', 'Commercial AI', 'sales', array('next_best_offer', 'retention'), array('plan_change', 'cancellation', 'offer_request'),
   'viewo_care.ai.agent_planner_llm', 'viewo_care.ai.orchestrator_llm', array(), array(), array('respect marketing consent'))
AS t(agent_id, name, description, version, status, owner, domain, skills, handles_intents, planner_model_service,
     specialist_model_service, tools, knowledge_sources, guardrails);

CREATE OR REPLACE TABLE viewo_care.ai.tool_registry (
  tool_name STRING, system STRING, access STRING, requires_consent BOOLEAN, human_in_the_loop STRING, data_source STRING, description STRING
) COMMENT 'AI Factory · Tool Registry (MCP tools exposed by the viewo-bss-oss-mcp app + AI Search).';

INSERT OVERWRITE viewo_care.ai.tool_registry VALUES
('crm_identify_by_national_id', 'CRM', 'read', false, 'no', 'lakebase: serving.customer_360 (national_id_hash)', 'DNI (checksum-validated, hash lookup) → customer (not verified)'),
('crm_verify_identity', 'CRM', 'read', false, 'no', 'lakebase: serving.customer_360 (pin_hash)', 'Hash-compare the security PIN → boolean only'),
('crm_get_customer_profile', 'CRM', 'read', false, 'no', 'lakebase: agent_api.customer_360 + churn_scores (row-level security)', 'Customer 360 (no raw PII) + churn propensity from the UC champion model'),
('crm_create_retention_followup', 'CRM', 'write', false, 'loyalty team calls back', 'lakebase: bss_ops.retention_followups', 'Loyalty callback for a high-risk customer after a service failure'),
('bss_get_invoices', 'BSS', 'read', false, 'no', 'lakebase: serving.billing_invoices', 'Invoice headers + document-AI evidence'),
('bss_get_invoice_lines', 'BSS', 'read', false, 'no', 'lakebase: serving.billing_invoices', 'Invoice lines'),
('bss_get_call_detail_records', 'BSS', 'read', false, 'no', 'lakebase: serving.billing_cdrs', 'Rated CDRs with rating-code policy'),
('bss_get_price_changes', 'BSS', 'read', false, 'no', 'lakebase: serving.customer_360', 'Notified price changes'),
('bss_get_tariff_plan', 'BSS', 'read', false, 'no', 'lakebase: serving.customer_360', 'Tariff conditions'),
('bss_create_billing_claim', 'BSS', 'write', false, 'above EUR 50', 'lakebase: bss_ops.billing_claims', 'Register refund claim'),
('oss_get_router_status', 'OSS', 'read', false, 'no', 'lakebase: serving.router_status', 'LEDs, firmware, events 48 h'),
('oss_check_network_incidents', 'OSS', 'read', false, 'no', 'lakebase: serving.router_status', 'Area incidents'),
('oss_get_known_issues', 'OSS', 'read', false, 'no', 'lakebase: serving.router_status', 'Known issues + blast radius'),
('oss_remote_reboot_router', 'OSS', 'write', true, 'customer consent', 'lakebase: bss_ops.remote_actions', 'Remote reboot'),
('oss_open_tech_ticket', 'OSS', 'write', false, 'no', 'lakebase: bss_ops.tech_tickets', 'Open / resolve ticket'),
('kb_search', 'AI Search', 'read', false, 'no', 'viewo_care.ai.kb_chunks_index', 'Hybrid RAG over manuals + KB');

CREATE OR REPLACE TABLE viewo_care.ai.model_routing_policy (
  use_case STRING, agent STRING, model_service STRING, priority STRING, slo_p95_s DOUBLE, max_eur_per_call DOUBLE, rationale STRING
) COMMENT 'AI Factory · model selection policy per use case (which model service each step uses and why).';

INSERT OVERWRITE viewo_care.ai.model_routing_policy VALUES
('intent_sentiment_detection', 'orchestrator', 'viewo_care.ai.intent_llm', 'latency-safety', 3.5, 0.002, 'Customer raw words: Jailbreak policy on this service only'),
('response_composition', 'orchestrator', 'viewo_care.ai.orchestrator_llm', 'latency', 3.0, 0.004, 'Spoken reply, short'),
('tool_planning', 'specialists', 'viewo_care.ai.agent_planner_llm', 'cost-latency', 2.0, 0.002, 'Cheap tool-calling'),
('billing_invoice_comparison', 'billing_agent', 'viewo_care.ai.billing_reasoning_llm', 'accuracy', 25.0, 0.06, 'Multi-document numeric reasoning; refunds depend on it'),
('wifi_troubleshooting', 'tech_support_agent', 'viewo_care.ai.wifi_support_llm', 'cost-latency', 6.0, 0.01, 'Knowledge comes from RAG context');

CREATE OR REPLACE TABLE viewo_care.ai.model_prices (model STRING, eur_per_1m_input_tokens DOUBLE, eur_per_1m_output_tokens DOUBLE)
COMMENT 'Estimated EUR price per 1M tokens used for live cost attribution (production would read system.billing.list_prices).';
INSERT OVERWRITE viewo_care.ai.model_prices VALUES
('claude-opus-5-5', 4.60, 23.00), ('claude-sonnet-5-5', 2.76, 13.80), ('claude-haiku-5-5', 0.92, 4.60), ('claude-sonnet-4-6', 2.76, 13.80),
('claude-opus-4-8', 4.60, 23.00), ('claude-haiku-4-5', 0.92, 4.60), ('llama-4-maverick', 0.46, 1.38), ('gpt-oss-120b', 0.14, 0.55), ('gpt-5-4-mini', 0.23, 1.84);

CREATE TABLE IF NOT EXISTS viewo_care.ai.prompt_registry (
  name STRING, version INT, alias STRING, template STRING, change_note STRING, created_by STRING, created_at TIMESTAMP
) COMMENT 'Governed prompt versions (fallback while the MLflow Prompt Registry preview is not enabled in this workspace).';
