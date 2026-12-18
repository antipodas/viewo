# Databricks notebook source
# MAGIC %md
# MAGIC # Refresh the serving layer after the Lakeflow pipeline
# MAGIC 1. Re-sync the five **Lakebase synced tables** (SNAPSHOT mode) so the agents read today's gold data in milliseconds.
# MAGIC 2. Sync the **AI Search** index over `gold.kb_chunks` (TRIGGERED).
# MAGIC
# MAGIC Runs as the 2nd task of the `viewo-care-daily` job (after the pipeline). Also runnable locally:
# MAGIC `DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python notebooks/00_refresh_serving.py`

# COMMAND ----------
# MAGIC %pip install -q "databricks-sdk==0.154.0"
# MAGIC %restart_python

# COMMAND ----------
import os
import time

from databricks.sdk import WorkspaceClient

prof = os.getenv("DATABRICKS_CONFIG_PROFILE")
w = WorkspaceClient(profile=prof) if prof else WorkspaceClient()
CATALOG = os.getenv("VIEWO_CATALOG", "viewo_care")
SYNCED = [f"viewo_care_lakebase.serving.{t}" for t in ("customer_360", "billing_invoices", "billing_cdrs", "router_status",
                                                                  "churn_scores")]

# COMMAND ----------
started = {}
for name in SYNCED:
    st = w.postgres.get_synced_table(name=f"synced_tables/{name}").status
    pid = st.pipeline_id
    upd = w.pipelines.start_update(pipeline_id=pid, full_refresh=False)
    started[name] = (pid, upd.update_id, time.time())
    print(f"started {name:<48} pipeline={pid} update={upd.update_id}")

idx = f"{CATALOG}.ai.kb_chunks_index"
w.vector_search_indexes.sync_index(index_name=idx)
print(f"AI Search sync triggered for {idx}")

# COMMAND ----------
pending = dict(started)
while pending:
    for name, (pid, uid, t0) in list(pending.items()):
        u = w.pipelines.get_update(pipeline_id=pid, update_id=uid).update
        state = u.state.value if u.state else "?"
        if state in ("COMPLETED", "FAILED", "CANCELED"):
            print(f"{name:<48} {state:<10} in {time.time() - t0:5.0f}s")
            if state != "COMPLETED":
                raise RuntimeError(f"synced table refresh failed: {name}")
            pending.pop(name)
    time.sleep(10)

for name in SYNCED:
    st = w.postgres.get_synced_table(name=f"synced_tables/{name}").status
    print(f"{name:<48} {st.detailed_state.value if st.detailed_state else st}")
print("index:", w.vector_search_indexes.get_index(index_name=idx).status.indexed_row_count, "rows indexed")
