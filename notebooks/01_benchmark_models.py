# Databricks notebook source
# MAGIC %md
# MAGIC # AI Factory · model benchmark per use case
# MAGIC Runs the **same hyper-contextualised case file** the agents build (golden customer CUST-004217, read from the gold serving
# MAGIC tables) against several models through **Unity AI Gateway**, and measures quality (deterministic scorers with ground truth +
# MAGIC an LLM judge), p50 latency and cost per call. Results land in `viewo_care.ai.model_benchmark` and drive the routing table in
# MAGIC `gateway/render_model_services.py`. Every run is an MLflow evaluation in the `viewo-care-agents` experiment.
# MAGIC
# MAGIC Job: `viewo-care-benchmark` · Local: `DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python notebooks/01_benchmark_models.py`

# COMMAND ----------
# MAGIC %pip install -q "mlflow[databricks]==3.17.1" "openai>=1.60" "databricks-sdk==0.154.0" "psycopg[binary,pool]>=3.2" "langgraph==1.2.14" "databricks-mcp==0.9.2"
# MAGIC %restart_python

# COMMAND ----------
import json
import os

for _k in ("DATABRICKS_WAREHOUSE_ID", "MLFLOW_EXPERIMENT_ID"):  # job parameters (widgets) → env; local runs set the env vars
    try:
        if dbutils.widgets.get(_k):  # noqa: F821
            os.environ[_k] = dbutils.widgets.get(_k)  # noqa: F821
    except Exception:
        pass
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
sys.path.insert(0, os.path.join(HERE, "..", "apps", "care_agent"))
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
os.environ.setdefault("MLFLOW_TRACING_SQL_WAREHOUSE_ID", os.getenv("DATABRICKS_WAREHOUSE_ID", "<warehouse-id>"))

import mlflow
from mlflow.genai.scorers import Guidelines, scorer
from openai import OpenAI

from care import llm as care_llm
from care import prompts
from care.workspace import gateway_token, sql, workspace_host, ws

CATALOG = os.getenv("VIEWO_CATALOG", "viewo_care")
EXPERIMENT_ID = os.getenv("MLFLOW_EXPERIMENT_ID", "<experiment-id>")
CID = "CUST-004217"
CANDIDATES = {
    "billing_invoice_comparison": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "gpt-oss-120b", "llama-4-maverick"],
    "wifi_troubleshooting": ["claude-sonnet-5-5", "claude-haiku-5-5", "llama-4-maverick", "gpt-oss-120b"],
}
N_RUNS = int(os.getenv("BENCH_RUNS", "2"))
profile = os.getenv("DATABRICKS_CONFIG_PROFILE")
mlflow.set_tracking_uri(f"databricks://{profile}" if profile else "databricks")

# COMMAND ----------
# Case files built from the same gold tables that are synced to Lakebase and served to the agents by MCP.
inv = sql(f"""SELECT invoice_id, billing_period, issue_date, connectivity_eur, tv_eur, mobile_eur, usage_eur, other_fees_eur, promotions_eur,
                     total_eur, vat_eur, lines_json, pdf_extraction_json FROM {CATALOG}.gold.billing_invoices
              WHERE customer_id = :c ORDER BY billing_period DESC LIMIT 3""", c=CID)
latest_period = inv[0]["billing_period"]
cdrs = sql(f"""SELECT cdr_id, msisdn, call_start, duration_s, destination_type, called_number, rating_code, rating_code_description, rating_code_status,
                      charge_eur_ex_vat, charge_eur_inc_vat FROM {CATALOG}.gold.billing_cdrs
               WHERE customer_id = :c AND billing_period = :p AND charge_eur_ex_vat > 0""", c=CID, p=latest_period)
cust = sql(f"SELECT full_name, plan_id, plan_name, plan_fee_eur, unlimited_national_calls, price_changes_json FROM {CATALOG}.gold.customer_360 WHERE customer_id = :c", c=CID)[0]
holder = lambda i: ((json.loads(i["pdf_extraction_json"]) or {}).get("response", {}).get("account_holder") or {}).get("value") if i.get("pdf_extraction_json") else None
BILLING = {
    "customer": {"customer_id": CID, "crm_name": cust["full_name"], "plan": cust["plan_name"]},
    "invoices": [{k: v for k, v in i.items() if k not in ("lines_json", "pdf_extraction_json")} | {"pdf_evidence": {"account_holder_on_bill": holder(i)}} for i in inv],
    "lines": {i["invoice_id"]: json.loads(i["lines_json"]) for i in inv[:2]},
    "charged_cdrs_latest_period": cdrs,
    "price_changes": json.loads(cust["price_changes_json"] or "[]"),
    "tariff_plan": {k: cust[k] for k in ("plan_id", "plan_name", "plan_fee_eur", "unlimited_national_calls")},
}
router = sql(f"""SELECT router_serial, model, firmware_version, power_led, fibre_led, wifi_led, wifi_clients, last_event, events_48h_json,
                        known_issue_id, known_issue_symptom, known_issue_resolution, remote_fix_success_rate, area_incident_id
                 FROM {CATALOG}.gold.router_status WHERE customer_id = :c""", c=CID)[0]
kb = ws().vector_search_indexes.query_index(index_name=f"{CATALOG}.ai.kb_chunks_index", columns=["chunk_id", "chunk_to_retrieve", "page"],
                                            query_text="WiFi not working, WiFi light off, fibre light green", num_results=4, query_type="HYBRID")
WIFI = {"router": {k: v for k, v in router.items() if not k.startswith(("known_issue", "remote_fix", "area_", "events_48h"))} | {"events_48h": json.loads(router.pop("events_48h_json") or "[]")},
        "network_incidents": {"open_incidents": [router["area_incident_id"]] if router["area_incident_id"] else [], "mass_outage": bool(router["area_incident_id"])},
        "known_issues": [{"id": router["known_issue_id"], "symptom": router["known_issue_symptom"], "resolution": router["known_issue_resolution"],
                          "remote_fix_success_rate": router["remote_fix_success_rate"]}] if router["known_issue_id"] else [],
        "documentation": [{"chunk_id": r[0], "text": r[1], "page": r[2]} for r in kb.result.data_array]}
print("billing case file:", len(json.dumps(BILLING, default=str)) // 4, "tokens est. · wifi evidence:", len(json.dumps(WIFI, default=str)) // 4, "tokens est.")

# COMMAND ----------
client = OpenAI(api_key=gateway_token(), base_url=f"{workspace_host()}/ai-gateway/mlflow/v1")


def call(model: str, system: str, user: str) -> dict:
    kw = {"extra_body": {"thinking": {"type": "disabled"}}} if "haiku" in model else {"extra_body": {"thinking": {"type": "between_tools"}}} if "sonnet" in model else {}
    t0 = time.time()
    b = client.chat.completions.with_raw_response.create(model=f"system.ai.{model}", max_tokens=8000, **kw,
                                                         messages=[{"role": "system", "content": system}, {"role": "user", "content": user}]).http_response.json()
    u = b.get("usage", {})
    text = care_llm._content_text(b["choices"][0]["message"].get("content"))
    try:
        parsed = care_llm.parse_json(text)
    except Exception:
        parsed = None
    return {"text": text, "json": parsed, "latency_ms": int((time.time() - t0) * 1000), "output_tokens": u.get("completion_tokens", 0),
            "cost_eur": care_llm.estimate_cost(model, u.get("prompt_tokens", 0), u.get("completion_tokens", 0))}


# COMMAND ----------
# Deterministic scorers — ground truth of the golden case (+€2.53 = €1.98 CPI price change + €0.55 wrongly rated call; KI-2026-117)
@scorer
def valid_json(outputs) -> bool:
    return outputs.get("json") is not None


@scorer
def difference_correct(outputs) -> bool:
    j = outputs.get("json") or {}
    return abs(float((j.get("comparison") or {}).get("difference_eur") or 0) - 2.53) < 0.011


@scorer
def wrong_charge_detected(outputs) -> bool:
    j = outputs.get("json") or {}
    return any(abs(float(w.get("amount_inc_vat_eur") or 0) - 0.55) < 0.011 for w in j.get("wrong_charges", []))


@scorer
def price_change_explained(outputs) -> bool:
    j = outputs.get("json") or {}
    return sum(1 for d in j.get("differences", []) if d.get("category") == "price_change") >= 2 or \
        any(d.get("category") == "price_change" and abs(float(d.get("amount_eur_inc_vat") or 0) - 1.98) < 0.011 for d in j.get("differences", []))


@scorer
def holder_mismatch_flagged(outputs) -> bool:
    j = outputs.get("json") or {}
    return any("byrne-kelly" in a.lower() for a in j.get("data_quality_alerts", []))


@scorer
def root_cause_correct(outputs) -> bool:
    j = outputs.get("json") or {}
    txt = json.dumps(j).lower()
    return ("3.4.2" in txt or "ki-2026-117" in txt) and (j.get("recommended_action") or {}).get("type") == "remote_reboot" and j.get("mass_outage") is False


concise_en = Guidelines(name="concise_plain_english", guidelines=["The response is in English, the explanations are concise and there is no repetition."])

# COMMAND ----------
mlflow.set_experiment(experiment_id=EXPERIMENT_ID)
sql(f"""CREATE TABLE IF NOT EXISTS {CATALOG}.ai.model_benchmark (use_case STRING, model STRING, quality_score DOUBLE, p50_latency_ms BIGINT,
        cost_eur_per_call DOUBLE, output_tokens BIGINT, runs INT, detail STRING, benchmarked_at TIMESTAMP)
        COMMENT 'AI Factory · model benchmark per use case (MLflow scorers, p50 latency, cost per call). Drives the Unity AI Gateway routing table.'""")
sql(f"DELETE FROM {CATALOG}.ai.model_benchmark WHERE benchmarked_at < current_timestamp() - INTERVAL 30 DAYS")
rows = []
for use_case, models in CANDIDATES.items():
    billing = use_case.startswith("billing")
    system, prompt_version = prompts.get("billing_specialist" if billing else "tech_specialist")
    user = ("CASE FILE:\n" + json.dumps(BILLING, default=str)) if billing else \
           ("Customer issue: WiFi not working since yesterday evening.\nEVIDENCE:\n" + json.dumps(WIFI, default=str))
    det = [valid_json, difference_correct, wrong_charge_detected, price_change_explained, holder_mismatch_flagged] if billing else [valid_json, root_cause_correct]
    for model in models:
        outs = []
        for _ in range(N_RUNS):
            try:
                outs.append(call(model, system, user))
            except Exception as e:
                print(f"  {model}: {str(e)[:160]}")
        if not outs:
            continue
        data = [{"inputs": {"use_case": use_case, "model": model, "run": i}, "outputs": o} for i, o in enumerate(outs)]
        with mlflow.start_run(run_name=f"benchmark · {use_case} · {model}"):
            res = mlflow.genai.evaluate(data=data, scorers=det + [concise_en])
            mlflow.log_params({"use_case": use_case, "model": model, "runs": len(outs), "prompt_version": prompt_version})
        m = res.metrics
        quality = round(0.85 * statistics.mean(m.get(f"{s.name}/mean", 0) for s in det) + 0.15 * m.get("concise_plain_english/mean", 0), 3)
        rows.append(dict(use_case=use_case, model=model, quality_score=quality, p50_latency_ms=int(statistics.median(o["latency_ms"] for o in outs)),
                         cost_eur_per_call=round(statistics.mean(o["cost_eur"] for o in outs), 5), output_tokens=int(statistics.mean(o["output_tokens"] for o in outs)),
                         runs=len(outs), detail=json.dumps({s.name: m.get(f"{s.name}/mean") for s in det + [concise_en]})))
        r = rows[-1]  # persist each result immediately (a network drop must not lose the whole benchmark)
        sql(f"INSERT INTO {CATALOG}.ai.model_benchmark VALUES (:u, :m, :q, :l, :c, :o, :r, :d, current_timestamp())",
            u=r["use_case"], m=r["model"], q=r["quality_score"], l=r["p50_latency_ms"], c=r["cost_eur_per_call"], o=r["output_tokens"], r=r["runs"], d=r["detail"])
        print(f"{use_case:<28} {model:<20} quality={quality:.2f}  p50={rows[-1]['p50_latency_ms'] / 1000:5.1f}s  €/call={rows[-1]['cost_eur_per_call']:.4f}  {rows[-1]['detail']}")

# COMMAND ----------
print("\n| use case | model | quality | p50 (s) | € / call |\n|---|---|---|---|---|")
for r in sorted(rows, key=lambda r: (r["use_case"], -r["quality_score"], r["p50_latency_ms"])):
    print(f"| {r['use_case']} | {r['model']} | {r['quality_score']:.2f} | {r['p50_latency_ms'] / 1000:.1f} | {r['cost_eur_per_call']:.4f} |")
