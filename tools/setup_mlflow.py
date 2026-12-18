"""Create the MLflow experiment for the agents with traces stored as Delta tables in Unity Catalog
(viewo_care.observability.viewo_traces_otel_spans / _logs / _metrics / _annotations).

Usage: DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python tools/setup_mlflow.py
"""
import inspect
import os

import mlflow
from databricks.sdk import WorkspaceClient
from mlflow.entities.trace_location import UnityCatalog

profile = os.environ["DATABRICKS_CONFIG_PROFILE"]
user = WorkspaceClient(profile=profile).current_user.me().user_name
mlflow.set_tracking_uri(f"databricks://{profile}")
params = inspect.signature(UnityCatalog).parameters
loc = UnityCatalog(**{k: v for k, v in {"catalog_name": "viewo_care", "schema_name": "observability", "table_prefix": "viewo_traces"}.items() if k in params})
exp = mlflow.set_experiment(experiment_name=f"/Users/{user}/viewo-care-agents", trace_location=loc)
print("experiment_id", exp.experiment_id, "trace_location", getattr(exp, "trace_location", None))
