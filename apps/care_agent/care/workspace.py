"""Shared Databricks workspace client (app service principal in Databricks Apps, CLI profile locally)."""
from __future__ import annotations

import os
import time
from functools import lru_cache

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementParameterListItem, StatementState

from . import config


@lru_cache(maxsize=1)
def ws() -> WorkspaceClient:
    profile = os.getenv("DATABRICKS_CONFIG_PROFILE")
    return WorkspaceClient(profile=profile) if profile and not os.getenv("DATABRICKS_CLIENT_ID") else WorkspaceClient()


def workspace_host() -> str:
    h = ws().config.host
    return h if h.startswith("http") else f"https://{h}"


def gateway_token() -> str:
    return ws().config.authenticate()["Authorization"].split(" ", 1)[1]


def sql(statement: str, **params) -> list[dict]:
    p = [StatementParameterListItem(name=k, value=None if v is None else str(v)) for k, v in params.items()]
    w = ws()
    r = w.statement_execution.execute_statement(statement=statement, warehouse_id=config.WAREHOUSE_ID, parameters=p or None,
                                                wait_timeout="30s", catalog=config.CATALOG)
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(0.4)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(r.status.error.message if r.status.error else str(r.status.state))
    if not r.result or not r.result.data_array:
        return []
    cols = [c.name for c in r.manifest.schema.columns]
    return [dict(zip(cols, row)) for row in r.result.data_array]
