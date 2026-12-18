# Databricks notebook source
# MAGIC %md
# MAGIC # Prepare the data for the demo day
# MAGIC The golden story says *"WiFi down since **yesterday** 21:07"*. Router telemetry, the open known issue and the area incidents are
# MAGIC anchored to a date, so on any other day the agent would say *"since the 19th of October"*. This notebook re-anchors **only**
# MAGIC that time-relative network data to the demo day (bills, CDRs, customers and the pilot history are not touched):
# MAGIC 1. Rewrites `network/telemetry/` (7 daily files), `network/known_issues/` and `network/incidents/` in the landing volume.
# MAGIC 2. Runs a **selective** update of the Lakeflow pipeline: full refresh of the telemetry streaming tables (old files removed,
# MAGIC    so nothing from the previous anchor survives) + refresh of the dependent tables (selective updates do not cascade).
# MAGIC
# MAGIC The next task of the `viewo-demo-prepare` job re-syncs the Lakebase serving tables (`00_refresh_serving.py`).
# MAGIC Started from the app (*Demo control* tab) or `databricks bundle run viewo_demo_prepare --params anchor=YYYY-MM-DD`.
# MAGIC Also runnable locally: `DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python notebooks/03_prepare_demo_day.py [YYYY-MM-DD]`

# COMMAND ----------
import io
import os

for _k in ("DATABRICKS_WAREHOUSE_ID", "MLFLOW_EXPERIMENT_ID"):  # job parameters (widgets) → env; local runs set the env vars
    try:
        if dbutils.widgets.get(_k):  # noqa: F821
            os.environ[_k] = dbutils.widgets.get(_k)  # noqa: F821
    except Exception:
        pass
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from databricks.sdk import WorkspaceClient

try:
    HERE = Path(__file__).resolve().parent
except NameError:  # Databricks notebook: the working directory is the notebook's folder
    HERE = Path(os.getcwd())
sys.path.insert(0, str(HERE.parent / "data_gen"))
import network  # noqa: E402

prof = os.getenv("DATABRICKS_CONFIG_PROFILE")
w = WorkspaceClient(profile=prof) if prof else WorkspaceClient()
CATALOG = os.getenv("VIEWO_CATALOG", "viewo_care")
LANDING = f"/Volumes/{CATALOG}/raw/landing"


def param(name: str, default: str = "") -> str:
    try:
        return dbutils.widgets.get(name) or default  # noqa: F821  (job parameter)
    except Exception:
        return os.getenv(name.upper(), default)


arg = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1][:2] == "20" else ""
ANCHOR = date.fromisoformat(param("anchor") or arg or datetime.now(ZoneInfo("Europe/Dublin")).date().isoformat())
PIPELINE_ID = param("pipeline_id") or next(p.pipeline_id for p in w.pipelines.list_pipelines(filter="name LIKE 'viewo-care-lakehouse'"))
print(f"demo day (anchor): {ANCHOR} · WiFi failure 'yesterday 21:07' = {ANCHOR - timedelta(days=1)} 21:07 · pipeline {PIPELINE_ID}")

# COMMAND ----------
# 1 · Rewrite the time-relative network files in the landing volume
routers = pd.read_csv(io.BytesIO(w.files.download(f"{LANDING}/network/routers/routers.csv").contents.read()))
files = network.reference(ANCHOR) | network.telemetry(routers, ANCHOR, np.random.default_rng(42))

old = [f.path for f in w.files.list_directory_contents(f"{LANDING}/network/telemetry/") if not f.is_directory]
for path in old:
    w.files.delete(path)
for rel, df in files.items():
    buf = io.BytesIO()
    if rel.endswith(".json"):
        df.to_json(buf, orient="records", lines=True, date_format="iso", force_ascii=False)
    else:
        df.to_csv(buf, index=False)
    buf.seek(0)
    w.files.upload(f"{LANDING}/{rel}", buf, overwrite=True)
tel = [r for r in files if "/telemetry/" in r]
print(f"removed {len(old)} telemetry files · wrote {len(tel)} ({tel[0].rsplit('_', 1)[1][:8]} → {tel[-1].rsplit('_', 1)[1][:8]}) "
      f"+ known issues + incidents · {sum(len(files[r]) for r in tel):,} events")

# COMMAND ----------
# 2 · Selective pipeline update: only the network tables and what depends on them
FULL = [f"{CATALOG}.bronze.network_telemetry", f"{CATALOG}.silver.router_events"]
REFRESH = [f"{CATALOG}.silver.known_issues", f"{CATALOG}.silver.network_incidents", f"{CATALOG}.gold.router_status", f"{CATALOG}.gold.ki117_exposure"]
upd = w.pipelines.start_update(pipeline_id=PIPELINE_ID, full_refresh_selection=FULL, refresh_selection=REFRESH)
t0 = time.time()
while True:
    u = w.pipelines.get_update(pipeline_id=PIPELINE_ID, update_id=upd.update_id).update
    state = u.state.value if u.state else "?"
    if state in ("COMPLETED", "FAILED", "CANCELED"):
        break
    time.sleep(10)
print(f"pipeline update {upd.update_id}: {state} in {time.time() - t0:.0f}s (full refresh: {', '.join(FULL)}; refresh: {', '.join(REFRESH)})")
if state != "COMPLETED":
    raise RuntimeError(f"pipeline update {upd.update_id} {state}")

# COMMAND ----------
# 3 · Check the golden router in gold before re-syncing Lakebase
r = w.statement_execution.execute_statement(
    warehouse_id=os.getenv("DATABRICKS_WAREHOUSE_ID", "<warehouse-id>"), wait_timeout="30s",
    statement=f"""SELECT wifi_led, known_issue_id, CAST(last_event_ts AS STRING) AS last_event_ts,
                         (SELECT count(*) FROM {CATALOG}.gold.router_status WHERE known_issue_id = 'KI-2026-117' AND wifi_led = 'off') AS ki117_off
                  FROM {CATALOG}.gold.router_status WHERE router_serial = '{network.GOLDEN_ROUTER}'""")
print("golden router in gold:", r.result.data_array[0] if r.result and r.result.data_array else r.status)
