> **Historical evidence — first deployment (2026-10-20 → 2026-10-21), pasted verbatim from that run.** That workspace deployment was torn down and redeployed from scratch on 2026-10-21, so ids and URLs below no longer resolve; at the time the golden customer was called Sarah and identity was PIN-only. **Current, re-collected evidence of the running build: [`evidence/run_2026-10-22/README.md`](../../run_2026-10-22/README.md).**

# Model benchmark · golden case (notebooks/01_benchmark_models.py, run 2026-10-20 17:37)

Same case file the agents build, 2 runs per model, MLflow scorers (deterministic ground truth + LLM judge). Rows also in `viewo_care.ai.model_benchmark`.

```
billing case file: 831 tokens est. · wifi evidence: 979 tokens est.
billing_invoice_comparison   claude-opus-5-5      quality=0.85  p50= 14.7s  €/call=0.0492  {"valid_json": 1.0, "difference_correct": 1.0, "wrong_charge_detected": 1.0, "price_change_explained": 1.0, "holder_mismatch_flagged": 1.0, "concise_plain_english": 0.0}
billing_invoice_comparison   claude-sonnet-5-5    quality=0.93  p50=  7.1s  €/call=0.0216  {"valid_json": 1.0, "difference_correct": 1.0, "wrong_charge_detected": 1.0, "price_change_explained": 1.0, "holder_mismatch_flagged": 1.0, "concise_plain_english": 0.5}
billing_invoice_comparison   claude-haiku-5-5     quality=0.85  p50=  5.6s  €/call=0.0069  {"valid_json": 1.0, "difference_correct": 1.0, "wrong_charge_detected": 1.0, "price_change_explained": 1.0, "holder_mismatch_flagged": 1.0, "concise_plain_english": 0.0}
billing_invoice_comparison   gpt-oss-120b         quality=1.00  p50=  6.9s  €/call=0.0011  {"valid_json": 1.0, "difference_correct": 1.0, "wrong_charge_detected": 1.0, "price_change_explained": 1.0, "holder_mismatch_flagged": 1.0, "concise_plain_english": 1.0}
billing_invoice_comparison   llama-4-maverick     quality=1.00  p50=  4.9s  €/call=0.0015  {"valid_json": 1.0, "difference_correct": 1.0, "wrong_charge_detected": 1.0, "price_change_explained": 1.0, "holder_mismatch_flagged": 1.0, "concise_plain_english": 1.0}
wifi_troubleshooting         claude-sonnet-5-5    quality=0.85  p50=  5.2s  €/call=0.0158  {"valid_json": 1.0, "root_cause_correct": 1.0, "concise_plain_english": 0.0}
wifi_troubleshooting         claude-haiku-5-5     quality=0.85  p50=  6.1s  €/call=0.0050  {"valid_json": 1.0, "root_cause_correct": 1.0, "concise_plain_english": 0.0}
wifi_troubleshooting         llama-4-maverick     quality=0.85  p50=  2.8s  €/call=0.0011  {"valid_json": 1.0, "root_cause_correct": 1.0, "concise_plain_english": 0.0}
wifi_troubleshooting         gpt-oss-120b         quality=0.85  p50=  4.1s  €/call=0.0006  {"valid_json": 1.0, "root_cause_correct": 1.0, "concise_plain_english": 0.0}
```


| use case | model | quality | p50 (s) | € / call |
|---|---|---|---|---|
| billing_invoice_comparison | llama-4-maverick | 1.00 | 4.9 | 0.0015 |
| billing_invoice_comparison | gpt-oss-120b | 1.00 | 6.9 | 0.0011 |
| billing_invoice_comparison | claude-sonnet-5-5 | 0.93 | 7.1 | 0.0216 |
| billing_invoice_comparison | claude-haiku-5-5 | 0.85 | 5.6 | 0.0069 |
| billing_invoice_comparison | claude-opus-5-5 | 0.85 | 14.7 | 0.0492 |
| wifi_troubleshooting | llama-4-maverick | 0.85 | 2.8 | 0.0011 |
| wifi_troubleshooting | gpt-oss-120b | 0.85 | 4.1 | 0.0006 |
| wifi_troubleshooting | claude-sonnet-5-5 | 0.85 | 5.2 | 0.0158 |
| wifi_troubleshooting | claude-haiku-5-5 | 0.85 | 6.1 | 0.0050 |
