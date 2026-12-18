"""Run a .sql file statement-by-statement on a Databricks SQL warehouse.

Usage: .venv/bin/python tools/run_sql.py sql/10_ai_factory_registries.sql [--profile <profile>]

Statements are separated by a line that ends with ';'. Lines starting with '--' are ignored.
"""
import argparse
import os
import sys
import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

WAREHOUSE_ID = os.getenv("WAREHOUSE_ID") or os.getenv("DATABRICKS_WAREHOUSE_ID")


def split_statements(text: str) -> list[str]:
    stmts, buf = [], []
    for line in text.splitlines():
        if line.strip().startswith("--") and not buf:
            continue
        buf.append(line)
        if line.rstrip().endswith(";"):
            stmt = "\n".join(buf).strip().rstrip(";").strip()
            if stmt:
                stmts.append(stmt)
            buf = []
    tail = "\n".join(buf).strip()
    if tail:
        stmts.append(tail)
    return stmts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"), help="Databricks CLI profile (or set DATABRICKS_CONFIG_PROFILE)")
    ap.add_argument("--warehouse", default=WAREHOUSE_ID, help="default: $WAREHOUSE_ID or $DATABRICKS_WAREHOUSE_ID, else the SQL warehouse of app viewo-care-agent")
    args = ap.parse_args()
    w = WorkspaceClient(profile=args.profile)
    if not args.warehouse:
        try:
            args.warehouse = next(r.sql_warehouse.id for r in w.apps.get("viewo-care-agent").resources if r.sql_warehouse)
        except Exception:
            sys.exit("set WAREHOUSE_ID (or DATABRICKS_WAREHOUSE_ID): the app viewo-care-agent does not exist yet in this workspace")
    for f in args.files:
        for i, stmt in enumerate(split_statements(open(f, encoding="utf-8").read()), 1):
            head = " ".join(stmt.split())[:110]
            t0 = time.time()
            r = w.statement_execution.execute_statement(statement=stmt, warehouse_id=args.warehouse, wait_timeout="50s")
            while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
                time.sleep(2)
                r = w.statement_execution.get_statement(r.statement_id)
            ok = r.status.state == StatementState.SUCCEEDED
            print(f"[{'OK' if ok else 'FAIL'}] {f}#{i} ({time.time() - t0:.1f}s) {head}")
            if not ok:
                print("   ", r.status.error.message if r.status.error else r.status)
                sys.exit(1)


if __name__ == "__main__":
    main()
