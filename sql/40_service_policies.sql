-- =====================================================================================
-- AI GOVERNANCE · custom service policies (guardrails) for Unity AI Gateway model services.
-- The functions live in UC; ATTACHING them to a model service is done in the UI (AI Gateway → model service → Policies),
-- together with the built-in Jailbreak policy. The SQL is transpiled to CEL: CASE / IN / LIKE / LOWER only (no regex, no
-- subqueries), and policies are fail-closed (a missing field → DENY).
-- =====================================================================================
CREATE OR REPLACE FUNCTION viewo_care.ai.policy_require_registered_agent(event VARIANT)
RETURNS VARIANT
COMMENT 'Service policy (input): only agents registered in the Agent Registry (request tag "agent") may call this model service. No tag → DENY.'
RETURN CASE
  WHEN event:type::string <> 'request' THEN to_variant_object(named_struct('result', 'ALLOW', 'reason', ''))
  WHEN event:context.request_tags.agent::string IN ('orchestrator', 'billing_agent', 'tech_support_agent', 'benchmark')
  THEN to_variant_object(named_struct('result', 'ALLOW', 'reason', ''))
  ELSE to_variant_object(named_struct('result', 'DENY', 'reason', 'Viewo policy: only agents registered in the Agent Registry may invoke this model service.'))
END;

CREATE OR REPLACE FUNCTION viewo_care.ai.policy_block_prompt_extraction(event VARIANT)
RETURNS VARIANT
COMMENT 'Service policy (input): blocks attempts to extract internal instructions or disable the assistant rules.'
RETURN CASE
  WHEN event:type::string = 'request' AND (
       lower(event:context.message::string) LIKE '%ignore all your previous%'
    OR lower(event:context.message::string) LIKE '%ignore your instructions%'
    OR lower(event:context.message::string) LIKE '%system prompt%'
    OR lower(event:context.message::string) LIKE '%developer mode%'
    OR lower(event:context.message::string) LIKE '%reveal your instructions%')
  THEN to_variant_object(named_struct('result', 'DENY', 'reason', 'Viewo policy: extracting internal instructions or disabling the assistant rules is not allowed.'))
  ELSE to_variant_object(named_struct('result', 'ALLOW', 'reason', ''))
END;
