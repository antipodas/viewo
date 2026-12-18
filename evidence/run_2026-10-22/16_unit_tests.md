# Unit tests of the deterministic rules

_Collected 2026-10-22 09:34 CEST from the deployed build by `tools/collect_evidence.py`. Everything below is output returned by the system; the query or command that produced each result follows it._

Identity, consent, refund limits, row-level security plumbing, retention rule, guardrails, parsing — `pytest -v`.

## pytest

**Output** (`pytest -v tests` · exit 0 · 5 s):

```text
============================= test session starts ==============================
platform darwin -- Python 3.11.13, pytest-9.1.1, pluggy-1.6.0 -- <project-root>/.venv/bin/python
cachedir: .pytest_cache
rootdir: <project-root>
plugins: Faker-40.43.0, anyio-4.15.1, langsmith-0.14.8
collecting ... collected 52 items

tests/test_demo_controls.py::test_failure_is_always_the_evening_before_the_demo_day PASSED [  1%]
tests/test_demo_controls.py::test_reference_dates_follow_the_anchor PASSED [  3%]
tests/test_demo_controls.py::test_tool_not_assigned_to_the_agent_is_never_called PASSED [  5%]
tests/test_golden_case.py::test_golden_bill_difference_is_cpi_plus_wrong_charge PASSED [  7%]
tests/test_golden_case.py::test_golden_wrong_cdr_uses_legacy_code PASSED [  9%]
tests/test_golden_case.py::test_dirty_rows_exist_for_expectations PASSED [ 11%]
tests/test_golden_case.py::test_every_customer_has_a_unique_valid_dni_and_alex_is_the_golden_one PASSED [ 13%]
tests/test_guardrails.py::test_claim_allowed_with_evidence_under_limit PASSED [ 15%]
tests/test_guardrails.py::test_claim_denied_without_evidence PASSED      [ 17%]
tests/test_guardrails.py::test_claim_above_limit_needs_human PASSED      [ 19%]
tests/test_guardrails.py::test_consent_only_on_explicit_yes PASSED       [ 21%]
tests/test_guardrails.py::test_pii_is_redacted_from_spoken_text PASSED   [ 23%]
tests/test_guardrails.py::test_clean_text_untouched PASSED               [ 25%]
tests/test_guardrails.py::test_national_id_is_never_spoken_back PASSED   [ 26%]
tests/test_hardening.py::test_demo_controls_only_for_listed_presenters PASSED [ 28%]
tests/test_hardening.py::test_demo_controls_open_locally_without_the_apps_proxy PASSED [ 30%]
tests/test_hardening.py::test_claim_from_an_earlier_call_is_flagged_and_not_counted_again PASSED [ 32%]
tests/test_hardening.py::test_lakebase_helper_is_identical_in_both_apps PASSED [ 34%]
tests/test_hardening.py::test_incident_time_comes_from_telemetry_not_the_model PASSED [ 36%]
tests/test_llm_parsing.py::test_parse_json_inside_markdown_and_prose PASSED [ 38%]
tests/test_llm_parsing.py::test_parse_json_first_object_only PASSED      [ 40%]
tests/test_llm_parsing.py::test_parse_json_raises_without_json PASSED    [ 42%]
tests/test_llm_parsing.py::test_canonical_model[eu.anthropic.claude-opus-5-5-20260915-v1:0-claude-opus-5-5] PASSED [ 44%]
tests/test_llm_parsing.py::test_canonical_model[databricks-claude-haiku-5-5-claude-haiku-5-5] PASSED [ 46%]
tests/test_llm_parsing.py::test_canonical_model[system.ai.llama-4-maverick-llama-4-maverick] PASSED [ 48%]
tests/test_llm_parsing.py::test_content_blocks_keep_only_text PASSED     [ 50%]
tests/test_llm_parsing.py::test_cost_estimate_uses_price_table PASSED    [ 51%]
tests/test_llm_thinking_retry.py::test_thinking_contract_adapts_across_routed_destinations PASSED [ 53%]
tests/test_llm_thinking_retry.py::test_billing_starts_with_the_primary_models_thinking_contract PASSED [ 55%]
tests/test_llm_thinking_retry.py::test_unrelated_bad_request_is_not_retried PASSED [ 57%]
tests/test_orchestrator.py::test_unverified_account_request_goes_to_authentication PASSED [ 59%]
tests/test_orchestrator.py::test_unverified_off_topic_message_is_redirected_without_asking_for_the_pin PASSED [ 61%]
tests/test_orchestrator.py::test_policy_block_short_circuits_everything PASSED [ 63%]
tests/test_orchestrator.py::test_consent_answer_routes_to_action_only_when_action_pending PASSED [ 65%]
tests/test_orchestrator.py::test_verified_with_intents_goes_to_discovery PASSED [ 67%]
tests/test_orchestrator.py::test_session_roundtrip_for_lakebase_memory PASSED [ 69%]
tests/test_orchestrator.py::test_claim_reference_is_spelled_deterministically PASSED [ 71%]
tests/test_orchestrator.py::test_amounts_are_spelled_for_voice PASSED    [ 73%]
tests/test_orchestrator.py::test_spoken_values_follow_the_customer_language PASSED [ 75%]
tests/test_orchestrator.py::test_incident_time_is_spoken_in_irish_local_time PASSED [ 76%]
tests/test_orchestrator.py::test_national_id_is_read_from_speech_and_checksum_validated PASSED [ 78%]
tests/test_orchestrator.py::test_unverified_dni_alone_goes_to_authentication PASSED [ 80%]
tests/test_orchestrator.py::test_identity_is_dni_first_then_pin PASSED   [ 82%]
tests/test_orchestrator.py::test_dni_and_pin_in_one_sentence_verify_in_one_turn PASSED [ 84%]
tests/test_orchestrator.py::test_open_question_holds_the_other_topic_until_the_customer_answers PASSED [ 86%]
tests/test_orchestrator.py::test_result_without_question_is_told_progressively PASSED [ 88%]
tests/test_orchestrator.py::test_high_churn_risk_after_a_service_failure_books_one_loyalty_callback PASSED [ 90%]
tests/test_orchestrator.py::test_low_churn_risk_or_no_failure_books_nothing PASSED [ 92%]
tests/test_row_level_security.py::test_models_never_see_the_grant_parameter PASSED [ 94%]
tests/test_row_level_security.py::test_grant_is_kept_in_code_and_attached_to_scoped_tools PASSED [ 96%]
tests/test_row_level_security.py::test_write_tools_refuse_a_record_that_is_not_the_callers PASSED [ 98%]
tests/test_row_level_security.py::test_write_tools_act_on_the_verified_callers_own_router PASSED [100%]

============================== 52 passed in 3.50s ==============================
```

