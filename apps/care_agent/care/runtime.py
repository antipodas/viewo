"""Process-level initialisation: MLflow tracing to Unity Catalog, Lakebase agent-state schema, AI Catalog cache, MCP discovery."""
import json
import logging
import os
from pathlib import Path

import mlflow

from . import config, registry, state, tools

log = logging.getLogger("care.runtime")


def init() -> None:
    os.environ.setdefault("MLFLOW_TRACING_SQL_WAREHOUSE_ID", config.WAREHOUSE_ID)
    profile = os.getenv("DATABRICKS_CONFIG_PROFILE")
    mlflow.set_tracking_uri(f"databricks://{profile}" if profile and not os.getenv("DATABRICKS_CLIENT_ID") else "databricks")
    mlflow.set_registry_uri("databricks-uc")
    if config.MLFLOW_EXPERIMENT_ID:
        try:
            mlflow.set_experiment(experiment_id=config.MLFLOW_EXPERIMENT_ID)  # bound to UC trace tables (observability.viewo_traces_*)
        except Exception as e:
            log.warning("MLflow experiment not set: %s", e)
    try:  # link every runtime trace to the orchestrator's LoggedModel version (UC: viewo_care.ai.orchestrator)
        ids = json.loads((Path(__file__).parent / "agent_models.json").read_text())
        mlflow.set_active_model(model_id=ids["orchestrator"])
    except Exception as e:
        log.info("active model not set: %s", e)
    try:
        state.init_schema()
    except Exception as e:
        log.warning("Lakebase agent_state init failed: %s", e)
    registry.load()
    try:
        tools.discover_tools(force=True)
    except Exception as e:
        log.warning("MCP discovery deferred: %s", e)
