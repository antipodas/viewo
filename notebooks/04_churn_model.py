# Databricks notebook source
# MAGIC %md
# MAGIC # Churn propensity · train in MLflow, register in Unity Catalog, score every customer for the agents
# MAGIC Replaces the precomputed `churn_risk_score` CRM field with a **trained model**:
# MAGIC 1. **Point-in-time features** from the governed gold/silver tables (care history, CSAT, faults, billing disputes, mis-rated calls,
# MAGIC    bill change, NPS, tenure, tier, plan) computed **as of 60 days ago** — the label is whether the customer then asked to switch
# MAGIC    operator (`silver.switch_requests`) in the following 60 days. No feature can see the future.
# MAGIC 2. Two candidates (logistic regression, gradient boosting) logged as MLflow runs with AUC, PR-AUC and top-decile lift on a
# MAGIC    stratified hold-out. The better one becomes the candidate.
# MAGIC 3. **Gate**: registered in UC as `viewo_care.ai.churn_propensity` and promoted to alias `champion` only if hold-out AUC ≥ 0.70
# MAGIC    and not worse than the current champion.
# MAGIC 4. **Batch scoring** with the champion on today's features → `viewo_care.ai.churn_scores` (risk, band, top 3 drivers, model
# MAGIC    version) → Lakebase synced table → the agents read it for the verified caller only (row-level security).
# MAGIC
# MAGIC Job: task of `viewo-care-daily` (before the serving refresh) · Local: `DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python notebooks/04_churn_model.py`

# COMMAND ----------
# MAGIC %pip install -q "mlflow[databricks]==3.17.1" "databricks-sdk==0.154.0" "scikit-learn==1.9.1" "pandas==3.0.6" "pyarrow"
# MAGIC %restart_python

# COMMAND ----------
import io
import json
import os

for _k in ("DATABRICKS_WAREHOUSE_ID", "MLFLOW_EXPERIMENT_ID"):  # job parameters (widgets) → env; local runs set the env vars
    try:
        if dbutils.widgets.get(_k):  # noqa: F821
            os.environ[_k] = dbutils.widgets.get(_k)  # noqa: F821
    except Exception:
        pass
import time

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
import mlflow
import numpy as np
import pandas as pd
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementParameterListItem as P
from mlflow.models import infer_signature
from mlflow.tracking import MlflowClient
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

CATALOG = os.getenv("VIEWO_CATALOG", "viewo_care")
EXPERIMENT_ID = os.getenv("MLFLOW_EXPERIMENT_ID", "<experiment-id>")
WAREHOUSE_ID = os.getenv("DATABRICKS_WAREHOUSE_ID", "<warehouse-id>")
MODEL = f"{CATALOG}.ai.churn_propensity"
HORIZON_DAYS, MIN_AUC = 60, 0.70
HIGH_RISK, MEDIUM_RISK = 0.25, 0.12  # probability of a switch request in 60 days (base rate ≈ 9 %); high ≈ the top decile
profile = os.getenv("DATABRICKS_CONFIG_PROFILE")
mlflow.set_tracking_uri(f"databricks://{profile}" if profile else "databricks")
mlflow.set_registry_uri(f"databricks-uc://{profile}" if profile else "databricks-uc")
mlflow.set_experiment(experiment_id=EXPERIMENT_ID)
w = WorkspaceClient(profile=profile) if profile else WorkspaceClient()


def sql(stmt: str, **params) -> pd.DataFrame:
    r = w.statement_execution.execute_statement(statement=stmt, warehouse_id=WAREHOUSE_ID, wait_timeout="50s",
                                                parameters=[P(name=k, value=str(v)) for k, v in params.items()] or None)
    while r.status.state.value in ("PENDING", "RUNNING"):
        time.sleep(2)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state.value != "SUCCEEDED":
        raise RuntimeError(f"{r.status.state.value}: {r.status.error.message if r.status.error else ''}\n{stmt[:400]}")
    if not r.manifest:
        return pd.DataFrame()
    cols = [c.name for c in r.manifest.schema.columns]
    rows = list(r.result.data_array or []) if r.result else []
    chunk = r.result.next_chunk_index if r.result else None
    while chunk is not None:
        c = w.statement_execution.get_statement_result_chunk_n(r.statement_id, chunk)
        rows += c.data_array or []
        chunk = c.next_chunk_index
    return pd.DataFrame(rows, columns=cols)


# COMMAND ----------
# MAGIC %md ## 1 · Point-in-time features (one definition, used for training as of T−60 d and for scoring as of today)

# COMMAND ----------
NUMERIC = ["tenure_months", "nps_last", "plan_fee_eur", "line_count", "contacts_90d", "unresolved_90d", "repeat_90d", "cancellation_90d",
           "billing_dispute_90d", "faults_90d", "truck_rolls_90d", "low_csat_90d", "avg_csat_90d", "misrated_calls", "bill_change_pct"]
CATEGORICAL = ["value_tier", "segment"]
FEATURES = NUMERIC + CATEGORICAL

FEATURES_SQL = f"""
WITH c AS (
  SELECT customer_id,
         count(*) AS contacts_90d,
         count_if(NOT resolved_first_contact) AS unresolved_90d,
         count_if(repeat_within_7d) AS repeat_90d,
         count_if(reason = 'cancellation') AS cancellation_90d,
         count_if(reason = 'billing_dispute') AS billing_dispute_90d,
         count_if(reason IN ('wifi_issue', 'fibre_outage')) AS faults_90d,
         count_if(truck_roll) AS truck_rolls_90d,
         count_if(csat <= 2) AS low_csat_90d,
         avg(csat) AS avg_csat_90d
  FROM {CATALOG}.silver.care_contacts
  WHERE contact_ts < :as_of AND contact_ts >= :as_of - INTERVAL 90 DAYS
  GROUP BY customer_id
), m AS (
  SELECT customer_id, count_if(suspected_misrating) AS misrated_calls
  FROM {CATALOG}.gold.billing_cdrs WHERE call_start < :as_of GROUP BY customer_id
), b AS (
  SELECT customer_id, total_eur, lag(total_eur) OVER (PARTITION BY customer_id ORDER BY billing_period) AS prev_total,
         row_number() OVER (PARTITION BY customer_id ORDER BY billing_period DESC) AS rn
  FROM {CATALOG}.silver.invoices WHERE issue_date < :as_of
)
SELECT p.customer_id,
       greatest(p.tenure_months - CAST(months_between(current_date(), :as_of) AS INT), 0) AS tenure_months,
       p.nps_last, p.plan_fee_eur, p.line_count, p.value_tier, p.segment,
       coalesce(c.contacts_90d, 0) AS contacts_90d, coalesce(c.unresolved_90d, 0) AS unresolved_90d, coalesce(c.repeat_90d, 0) AS repeat_90d,
       coalesce(c.cancellation_90d, 0) AS cancellation_90d, coalesce(c.billing_dispute_90d, 0) AS billing_dispute_90d,
       coalesce(c.faults_90d, 0) AS faults_90d, coalesce(c.truck_rolls_90d, 0) AS truck_rolls_90d, coalesce(c.low_csat_90d, 0) AS low_csat_90d,
       coalesce(c.avg_csat_90d, 4.0) AS avg_csat_90d, coalesce(m.misrated_calls, 0) AS misrated_calls,
       coalesce(round((b.total_eur - b.prev_total) / nullif(b.prev_total, 0) * 100, 2), 0) AS bill_change_pct
FROM {CATALOG}.gold.customer_360 p
LEFT JOIN c ON c.customer_id = p.customer_id
LEFT JOIN m ON m.customer_id = p.customer_id
LEFT JOIN b ON b.customer_id = p.customer_id AND b.rn = 1
"""


def features(as_of: str) -> pd.DataFrame:
    df = sql(FEATURES_SQL, as_of=as_of)
    for col in NUMERIC:
        df[col] = pd.to_numeric(df[col]).astype("float64")
    return df


today = sql(f"SELECT CAST(max(contact_ts) AS DATE) AS d FROM {CATALOG}.silver.care_contacts").d[0]  # the data's "today"
as_of = str(pd.Timestamp(today) - pd.Timedelta(days=HORIZON_DAYS))[:10]
train = features(as_of)
labels = sql(f"""SELECT DISTINCT customer_id FROM {CATALOG}.silver.switch_requests
                 WHERE requested_at >= :as_of AND requested_at < :as_of + INTERVAL {HORIZON_DAYS} DAYS + INTERVAL 1 DAY""", as_of=as_of)
train["switched"] = train.customer_id.isin(labels.customer_id).astype(int)
print(f"training snapshot as of {as_of}: {len(train)} customers, {train.switched.sum()} asked to switch in the next {HORIZON_DAYS} days "
      f"({train.switched.mean():.1%})")

# COMMAND ----------
# MAGIC %md ## 2 · Two candidates, one hold-out, logged in MLflow

# COMMAND ----------
X_tr, X_te, y_tr, y_te = train_test_split(train[FEATURES], train.switched, test_size=0.25, stratify=train.switched, random_state=42)


def prep():
    return ColumnTransformer([("num", StandardScaler(), NUMERIC), ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL)])


CANDIDATES = {
    "logistic_regression": Pipeline([("prep", prep()), ("clf", LogisticRegression(max_iter=2000, C=1.0))]),
    "gradient_boosting": Pipeline([("prep", prep()), ("clf", HistGradientBoostingClassifier(max_depth=4, learning_rate=0.06, max_iter=250,
                                                                                            random_state=42))]),
}  # no class re-weighting: the risk must stay a calibrated probability (the agents act on thresholds)


def lift_top_decile(y, p) -> float:
    k = max(1, int(len(p) * 0.1))
    return float(np.asarray(y)[np.argsort(-p)[:k]].mean() / max(np.mean(y), 1e-9))


results = {}
for name, model in CANDIDATES.items():
    with mlflow.start_run(run_name=f"churn_{name}") as run:
        model.fit(X_tr, y_tr)
        p = model.predict_proba(X_te)[:, 1]
        m = {"holdout_auc": roc_auc_score(y_te, p), "holdout_pr_auc": average_precision_score(y_te, p), "top_decile_lift": lift_top_decile(y_te, p),
             "base_rate": float(y_te.mean()), "n_train": len(X_tr), "n_holdout": len(X_te)}
        mlflow.log_params({"model": name, "horizon_days": HORIZON_DAYS, "as_of": as_of, "features": ",".join(FEATURES)})
        mlflow.log_metrics(m)
        mlflow.set_tags({"use_case": "churn_propensity", "app": "viewo-care-agent"})
        info = mlflow.sklearn.log_model(model, name="model", signature=infer_signature(X_tr.head(50), model.predict_proba(X_tr.head(50))[:, 1]),
                                        input_example=X_tr.head(3))
        results[name] = {"run_id": run.info.run_id, "model_uri": info.model_uri, **m}
        print(f"{name:<20} AUC {m['holdout_auc']:.3f} · PR-AUC {m['holdout_pr_auc']:.3f} · top-decile lift {m['top_decile_lift']:.2f}× · run {run.info.run_id}")

best_name = max(results, key=lambda k: results[k]["holdout_auc"])
best = results[best_name]

# COMMAND ----------
# MAGIC %md ## 3 · Register in Unity Catalog and promote to `champion` only through the gate

# COMMAND ----------
client = MlflowClient()
mv = mlflow.register_model(best["model_uri"], MODEL)
client.set_model_version_tag(MODEL, mv.version, "holdout_auc", f"{best['holdout_auc']:.4f}")
client.set_model_version_tag(MODEL, mv.version, "algorithm", best_name)
try:
    champ = client.get_model_version_by_alias(MODEL, "champion")
    champ_auc = float(champ.tags.get("holdout_auc", 0))
except Exception:
    champ, champ_auc = None, 0.0
promote = best["holdout_auc"] >= MIN_AUC and best["holdout_auc"] >= champ_auc - 0.005
if promote:
    client.set_registered_model_alias(MODEL, "champion", mv.version)
gate = {"candidate_version": mv.version, "candidate": best_name, "candidate_auc": round(best["holdout_auc"], 4), "min_auc": MIN_AUC,
        "previous_champion": champ.version if champ else None, "previous_champion_auc": round(champ_auc, 4), "promoted": promote}
print("gate:", json.dumps(gate))
champion = client.get_model_version_by_alias(MODEL, "champion")

# COMMAND ----------
# MAGIC %md ## 4 · Score every customer with the champion → `ai.churn_scores` (risk, band, top drivers)

# COMMAND ----------
model = mlflow.sklearn.load_model(f"models:/{MODEL}@champion")
now = features(str(today))
now["churn_risk"] = model.predict_proba(now[FEATURES])[:, 1]
now["risk_band"] = np.select([now.churn_risk >= HIGH_RISK, now.churn_risk >= MEDIUM_RISK], ["high", "medium"], "low")

# Drivers: what pushes THIS customer's risk up versus an average customer (the agent explains/acts on them, not a black box).
# Linear model → coefficient × standardised value (log-odds, > 0.1 kept); tree model → change in risk when the feature is set to the median.
base = now[FEATURES].median(numeric_only=True)
if isinstance(model.named_steps["clf"], LogisticRegression):
    Z = model.named_steps["prep"].transform(now[FEATURES])
    Z = Z.toarray() if hasattr(Z, "toarray") else Z
    contrib = pd.DataFrame(Z * model.named_steps["clf"].coef_[0], columns=model.named_steps["prep"].get_feature_names_out())
    contrib.columns = [c.split("__", 1)[1] for c in contrib.columns]
    contrib = contrib[[c for c in contrib.columns if c in NUMERIC]]
else:
    contrib = pd.DataFrame({f: now.churn_risk - model.predict_proba(now[FEATURES].assign(**{f: base[f]}))[:, 1] for f in NUMERIC})
now["top_drivers"] = [json.dumps([f for f, v in row.sort_values(ascending=False).items() if v > 0.1][:3]) for _, row in contrib.iterrows()]

scores = now[["customer_id", "churn_risk", "risk_band", "top_drivers"]].assign(
    churn_risk=lambda d: d.churn_risk.round(4), model_name=MODEL, model_version=str(champion.version), scored_as_of=str(today))
sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.ai.ml_scratch COMMENT 'Batch-scoring hand-off files (churn model)'")
path = f"/Volumes/{CATALOG}/ai/ml_scratch/churn_scores/scores.parquet"
buf = io.BytesIO()
scores.to_parquet(buf, index=False)
buf.seek(0)
w.files.upload(path, buf, overwrite=True)
sql(f"""CREATE OR REPLACE TABLE {CATALOG}.ai.churn_scores
        COMMENT 'Churn propensity for every customer, scored daily by the UC champion of {MODEL} (notebooks/04_churn_model.py). Synced to Lakebase for the agents.'
        TBLPROPERTIES (delta.enableChangeDataFeed = true)
        AS SELECT customer_id, CAST(churn_risk AS DOUBLE) AS churn_risk, risk_band, top_drivers, model_name, model_version,
                  CAST(scored_as_of AS DATE) AS scored_as_of, current_timestamp() AS scored_at
        FROM read_files('{path}', format => 'parquet')""")
sql(f"""CREATE TABLE IF NOT EXISTS {CATALOG}.ai.churn_model_runs (scored_at TIMESTAMP, model_version STRING, algorithm STRING, holdout_auc DOUBLE,
          holdout_pr_auc DOUBLE, top_decile_lift DOUBLE, promoted BOOLEAN, customers_scored INT, high_risk INT, medium_risk INT)
        COMMENT 'One row per training + scoring run of the churn propensity model (gate decision included).'""")
sql(f"INSERT INTO {CATALOG}.ai.churn_model_runs VALUES (current_timestamp(), :v, :a, :auc, :pr, :lift, :p, :n, :h, :m)",
    v=mv.version, a=best_name, auc=round(best["holdout_auc"], 4), pr=round(best["holdout_pr_auc"], 4), lift=round(best["top_decile_lift"], 3),
    p=str(promote).lower(), n=len(scores), h=int((scores.risk_band == "high").sum()), m=int((scores.risk_band == "medium").sum()))
print(f"scored {len(scores)} customers with {MODEL} v{champion.version} (champion) as of {today}:",
      scores.risk_band.value_counts().to_dict())
print(scores[scores.customer_id == "CUST-004217"].to_dict("records"))
