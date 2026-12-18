"""Lakebase (Postgres) connection pool with Databricks OAuth token rotation.

Inside a Databricks App with a `postgres` resource, the platform injects PGHOST / PGPORT / PGDATABASE / PGUSER and the
endpoint path; the password is a short-lived OAuth token minted for the app's service principal. Locally the same code
works with a CLI profile (DATABRICKS_CONFIG_PROFILE) and LAKEBASE_ENDPOINT.

This file is shared verbatim by both apps (bss_oss_mcp, care_agent).
"""
from __future__ import annotations

import os
import threading
import time
from typing import Any, Iterable

import psycopg
from databricks.sdk import WorkspaceClient
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

ENDPOINT = os.getenv("LAKEBASE_ENDPOINT", "projects/viewo-care/branches/production/endpoints/primary")
_w: WorkspaceClient | None = None
_token: dict[str, Any] = {"value": None, "exp": 0.0}
_lock = threading.Lock()
_pool: ConnectionPool | None = None


def _ws() -> WorkspaceClient:
    global _w
    if _w is None:
        prof = os.getenv("DATABRICKS_CONFIG_PROFILE")
        _w = WorkspaceClient(profile=prof) if prof and not os.getenv("DATABRICKS_CLIENT_ID") else WorkspaceClient()
    return _w


def _password() -> str:
    with _lock:
        if not _token["value"] or _token["exp"] < time.time() + 300:  # tokens live 1 h; refresh 5 min early
            _token["value"] = _ws().postgres.generate_database_credential(endpoint=ENDPOINT).token
            _token["exp"] = time.time() + 3000
        return _token["value"]


class _TokenConnection(psycopg.Connection):
    @classmethod
    def connect(cls, conninfo: str = "", **kwargs):  # type: ignore[override]
        kwargs["password"] = _password()
        return super().connect(conninfo, **kwargs)


def _conninfo() -> str:
    host = os.getenv("PGHOST") or _ws().postgres.get_endpoint(name=ENDPOINT).status.hosts.host
    user = os.getenv("PGUSER") or _ws().current_user.me().user_name
    return f"host={host} port={os.getenv('PGPORT', '5432')} dbname={os.getenv('PGDATABASE', 'databricks_postgres')} user={user} sslmode=require"


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(_conninfo(), connection_class=_TokenConnection, min_size=1, max_size=int(os.getenv("PG_POOL_MAX", "8")),
                               max_lifetime=2400, kwargs={"row_factory": dict_row, "autocommit": True}, open=True)
    return _pool


def query(sql: str, params: Iterable[Any] = ()) -> list[dict]:
    with pool().connection() as c:
        cur = c.execute(sql, tuple(params))
        return cur.fetchall() if cur.description else []


def execute(sql: str, params: Iterable[Any] = ()) -> None:
    with pool().connection() as c:
        c.execute(sql, tuple(params))
