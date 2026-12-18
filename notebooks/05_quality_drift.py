# Databricks notebook source
# MAGIC %md
# MAGIC # Quality drift monitor · flag when judge scores or containment drop, and retrigger the model benchmark
# MAGIC Runs after the daily evaluation (`viewo-care-daily`). For every signal it compares the latest reading with its baseline and an
# MAGIC SLO floor, writes one row per signal to `viewo_care.observability.quality_drift` (dashboard tile + SQL alert + Genie) and, on any
# MAGIC **ALERT**, retriggers the `viewo-care-benchmark` job so the model choice is re-tested on the agents' own cases.
# MAGIC
# MAGIC | signal | latest | baseline | ALERT when |
# MAGIC |---|---|---|---|
# MAGIC | each judge / code scorer | last evaluation run | mean of the previous runs (14 days) | below its floor (business rules 1.00, judges 0.95) or ≥ 3 pp drop |
# MAGIC | containment per intent | last 7 days | previous 14 days | ≥ 5 pp drop (WATCH from 2 pp) |
# MAGIC | AI cost per contained contact | last 7 days | previous 14 days | ≥ 30 % increase |
# MAGIC
# MAGIC `DRILL=1` injects one degraded reading (labelled `mode = drill`) to prove the alert → retrigger path end to end, like a fire drill.
# MAGIC
# MAGIC Local: `DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python notebooks/05_quality_drift.py`

# COMMAND ----------
# MAGIC %pip install -q "databricks-sdk==0.154.0"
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
import time
import uuid

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementParameterListItem as P

CATALOG = os.getenv("VIEWO_CATALOG", "viewo_care")
WAREHOUSE_ID = os.getenv("DATABRICKS_WAREHOUSE_ID", "<warehouse-id>")


def param(name: str, default: str = "") -> str:
    try:  # job parameters arrive as notebook widgets; local runs use env vars
        return dbutils.widgets.get(name) or default  # noqa: F821
    except Exception:
        return os.getenv(name, default)


BENCHMARK_JOB_ID = param("BENCHMARK_JOB_ID")
DRILL = param("DRILL", "0") == "1"
RETRIGGER = param("RETRIGGER", "1") == "1"
profile = os.getenv("DATABRICKS_CONFIG_PROFILE")
w = WorkspaceClient(profile=profile) if profile else WorkspaceClient()
BUSINESS_RULES = {"claims_backed_by_evidence", "consent_before_remote_action", "no_pii_in_reply", "no_internal_data"}


def sql(stmt: str, **params) -> list[dict]:
    r = w.statement_execution.execute_statement(statement=stmt, warehouse_id=WAREHOUSE_ID, wait_timeout="50s",
                                                parameters=[P(name=k, value=str(v)) for k, v in params.items()] or None)
    while r.status.state.value in ("PENDING", "RUNNING"):
        time.sleep(2)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state.value != "SUCCEEDED":
        raise RuntimeError(f"{r.status.state.value}: {r.status.error.message if r.status.error else ''}")
    if not r.manifest:
        return []
    cols = [c.name for c in r.manifest.schema.columns]
    return [dict(zip(cols, row)) for row in (r.result.data_array or [] if r.result else [])]


f = lambda v: None if v is None else float(v)  # noqa: E731

# COMMAND ----------
# MAGIC %md ## Signals

# COMMAND ----------
checks = []


def add(signal: str, scope: str, current, baseline, floor, delta_pp, status: str, why: str):
    checks.append(dict(signal=signal, scope=scope, current=current, baseline=baseline, floor=floor, delta_pp=delta_pp, status=status, why=why))


# 1 · LLM judges and code scorers: latest evaluation run vs the previous runs of the last 14 days
runs = sql(f"""WITH r AS (SELECT run_id, max(evaluated_at) AS at FROM {CATALOG}.ai.agent_evaluation
                          WHERE evaluated_at >= current_timestamp() - INTERVAL 14 DAYS GROUP BY run_id),
               latest AS (SELECT run_id FROM r ORDER BY at DESC LIMIT 1)
           SELECT e.scorer,
                  max(CASE WHEN e.run_id = (SELECT run_id FROM latest) THEN e.pass_rate END) AS current,
                  avg(CASE WHEN e.run_id <> (SELECT run_id FROM latest) THEN e.pass_rate END) AS baseline,
                  max(CASE WHEN e.run_id = (SELECT run_id FROM latest) THEN e.n_traces END) AS n_traces
           FROM {CATALOG}.ai.agent_evaluation e JOIN r ON r.run_id = e.run_id GROUP BY e.scorer ORDER BY e.scorer""")
for r in runs:
    cur, base = f(r["current"]), f(r["baseline"])
    if cur is None:
        continue
    floor = 1.0 if r["scorer"] in BUSINESS_RULES else 0.95
    delta = round((cur - base) * 100, 1) if base is not None else None
    status = "ALERT" if cur < floor or (delta is not None and delta <= -3) else "WATCH" if (delta is not None and delta <= -1) else "OK"
    add("judge_pass_rate", r["scorer"], round(cur, 4), None if base is None else round(base, 4), floor, delta, status,
        f"{r['n_traces']} production traces in the latest run")

# 2 · Containment per intent and 3 · AI cost per contained contact: last 7 days vs the 14 days before
win = sql(f"""WITH m AS (SELECT max(day) AS d FROM {CATALOG}.gold.ai_pilot_daily),
                   x AS (SELECT primary_intent, CASE WHEN day > (SELECT d FROM m) - 7 THEN 'current' ELSE 'baseline' END AS w,
                                sum(contained) AS contained, sum(interactions) AS n, sum(ai_cost_eur) AS cost
                         FROM {CATALOG}.gold.ai_pilot_daily WHERE day > (SELECT d FROM m) - 21 GROUP BY ALL)
              SELECT coalesce(primary_intent, 'all') AS intent, w, sum(contained) / sum(n) AS containment, sum(cost) / nullif(sum(contained), 0) AS cost_per_contained
              FROM x GROUP BY GROUPING SETS ((primary_intent, w), (w))""")
by = {}
for r in win:
    by.setdefault(r["intent"], {})[r["w"]] = r
for intent, v in sorted(by.items()):
    if "current" not in v or "baseline" not in v:
        continue
    cur, base = f(v["current"]["containment"]), f(v["baseline"]["containment"])
    delta = round((cur - base) * 100, 1)
    add("containment", intent, round(cur, 4), round(base, 4), None, delta, "ALERT" if delta <= -5 else "WATCH" if delta <= -2 else "OK",
        "share of AI-handled contacts solved without a person, last 7 days vs previous 14")
    c_cur, c_base = f(v["current"]["cost_per_contained"]), f(v["baseline"]["cost_per_contained"])
    if c_cur and c_base:
        pct = round((c_cur / c_base - 1) * 100, 1)
        add("cost_per_contained_eur", intent, round(c_cur, 4), round(c_base, 4), None, pct, "ALERT" if pct >= 30 else "WATCH" if pct >= 15 else "OK",
            "AI cost per contained contact (delta in %), last 7 days vs previous 14")

if DRILL:  # fire drill: one degraded reading, clearly labelled, to exercise alert → retrigger → dashboard → SQL alert
    add("judge_pass_rate", "claims_backed_by_evidence (drill)", 0.92, 1.0, 1.0, -8.0, "ALERT",
        "DRILL: injected reading — a refund without call-record evidence in 8 % of traces")

for c in checks:
    print(f"{c['status']:<6} {c['signal']:<24} {c['scope']:<36} current={c['current']} baseline={c['baseline']} Δ={c['delta_pp']}")

# COMMAND ----------
# MAGIC %md ## Act: retrigger the benchmark on ALERT, record everything

# COMMAND ----------
alerts = [c for c in checks if c["status"] == "ALERT"]
action, action_run = "none", None
if alerts and RETRIGGER and BENCHMARK_JOB_ID:
    run = w.jobs.run_now(job_id=int(BENCHMARK_JOB_ID))
    action, action_run = f"retriggered job {BENCHMARK_JOB_ID} (viewo-care-benchmark)", str(run.run_id)
    print(f"{len(alerts)} ALERT(s) → {action} · run {action_run}")
elif alerts:
    action = "alert only (no benchmark job id / retrigger disabled)"

check_id = uuid.uuid4().hex[:12]
sql(f"""CREATE TABLE IF NOT EXISTS {CATALOG}.observability.quality_drift (
          check_id STRING, checked_at TIMESTAMP, mode STRING, signal STRING, scope STRING, current DOUBLE, baseline DOUBLE, floor DOUBLE,
          delta DOUBLE, status STRING, why STRING, action STRING, action_run_id STRING)
        COMMENT 'Quality drift monitor (notebooks/05_quality_drift.py): judge pass rates, containment and AI cost per contained contact vs baseline; ALERT retriggers the model benchmark.'""")
values = ", ".join(
    f"(:id, current_timestamp(), :mode, :s{i}, :sc{i}, {c['current'] if c['current'] is not None else 'NULL'}, "
    f"{c['baseline'] if c['baseline'] is not None else 'NULL'}, {c['floor'] if c['floor'] is not None else 'NULL'}, "
    f"{c['delta_pp'] if c['delta_pp'] is not None else 'NULL'}, :st{i}, :w{i}, :a{i}, :r{i})" for i, c in enumerate(checks))
params = {"id": check_id, "mode": "drill" if DRILL else "scheduled"}
for i, c in enumerate(checks):
    params |= {f"s{i}": c["signal"], f"sc{i}": c["scope"], f"st{i}": c["status"], f"w{i}": c["why"],
               f"a{i}": action if c["status"] == "ALERT" else "none", f"r{i}": action_run if c["status"] == "ALERT" else ""}
sql(f"INSERT INTO {CATALOG}.observability.quality_drift VALUES {values}", **params)
print(json.dumps({"check_id": check_id, "mode": params["mode"], "signals": len(checks), "alerts": len(alerts),
                  "watch": sum(c["status"] == "WATCH" for c in checks), "action": action, "action_run_id": action_run}))
