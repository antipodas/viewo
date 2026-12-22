#!/usr/bin/env python3
"""Find, stop or delete every object the Viewo agentic care deploy creates. Standard library + Databricks CLI only.

Called by scripts/teardown.sh. Modes:
  --dry-run            read-only: list what still exists and whether it bills while idle. Makes no changes.
  (default)            list, ask for DELETE (or --yes), delete in dependency order, then re-run the check.
  --stop-only          stop the idle billers (apps, Lakebase compute). Keeps all data. Deletes nothing.
  --keep-secret-scope  keep the viewo-care secret scope (it holds the Azure Speech key or its placeholder).

Names come from the bundle defaults in databricks.yml, or from BUNDLE_VAR_catalog / BUNDLE_VAR_lakebase_project when set.
The SQL warehouse is never touched: the demo looks it up by name, it does not create it.
Exit codes: 0 clean (or teardown done), 1 teardown incomplete or leftovers, 2 could not check, refused or not confirmed,
3 dry-run found demo resources.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BUNDLE_NAME = "viewo_agentic_care"

CATALOG = os.getenv("BUNDLE_VAR_catalog") or "viewo_care"
LAKEBASE_PROJECT = os.getenv("BUNDLE_VAR_lakebase_project") or "viewo-care"
LAKEBASE_BRANCH = "production"
LAKEBASE_ENDPOINT = "primary"
LAKEBASE_CATALOG = "viewo_care_lakebase"  # the UC catalog that registers the Lakebase database
SYNCED_TABLES = ["customer_360", "billing_invoices", "billing_cdrs", "router_status", "churn_scores"]
CDF_CONFIGS = ["sync_bss_ops", "sync_agent_state"]  # Lakehouse Sync, created by scripts/lakebase_setup.py
MODEL_SERVICES = ["intent_llm", "orchestrator_llm", "agent_planner_llm", "billing_reasoning_llm", "wifi_support_llm"]
APPS = ["viewo-care-agent", "viewo-bss-oss-mcp"]  # the care app first: it depends on the MCP app
JOBS = ["viewo-care-daily", "viewo-care-benchmark", "viewo-demo-prepare"]
PIPELINE = "viewo-care-lakehouse"
DASHBOARD = "Viewo · Agentic Care Outcomes"
GENIE_SPACE = "Viewo · Care & Revenue Assurance Genie"
ALERTS = [
    "[Viewo] LLM failure-retry rate above 5 percent today",
    "[Viewo] Daily AI cost above 1.5x the 14-day average",
    "[Viewo] Quality drift: a judge score, containment or cost per contained contact crossed its threshold",
]
VS_ENDPOINT = "viewo-care-search"
VS_INDEX = f"{CATALOG}.ai.kb_chunks_index"
SECRET_SCOPE = "viewo-care"
EXPERIMENT_NAME = "viewo-care-agents"

EXIT_OK, EXIT_LEFT, EXIT_ABORT, EXIT_FOUND = 0, 1, 2, 3

NOT_FOUND = re.compile(r"NOT_FOUND|RESOURCE_DOES_NOT_EXIST|does not exist|doesn't exist|not found|HTTP 404", re.I)
APP_BILLS = "yes, while running"
LAKEBASE_BILLS = "yes, while active"
VS_BILLS = "yes, always on"
NO_IDLE = "no"


@dataclass
class Item:
    kind: str
    name: str
    state: str  # EXISTS | GONE | UNKNOWN | FOREIGN
    bills: str = NO_IDLE
    note: str = ""
    extra: dict = field(default_factory=dict)
    keep: bool = False  # exists, but the user asked to keep it


@dataclass
class Ctx:
    profile: str
    target: str
    me: str = ""
    keep_scope: bool = False

    @property
    def experiment(self) -> str:
        return f"/Users/{self.me}/{EXPERIMENT_NAME}"

    @property
    def workspace_path(self) -> str:
        return f"/Workspace/Users/{self.me}/.bundle/{BUNDLE_NAME}/{self.target}"

    @property
    def local_state(self) -> Path:
        return REPO / ".databricks" / "bundle" / self.target

    @property
    def endpoint_path(self) -> str:
        return f"projects/{LAKEBASE_PROJECT}/branches/{LAKEBASE_BRANCH}/endpoints/{LAKEBASE_ENDPOINT}"

    @property
    def db_path(self) -> str:
        return f"projects/{LAKEBASE_PROJECT}/branches/{LAKEBASE_BRANCH}/databases/databricks-postgres"


class StepFailed(Exception):
    pass


# ----------------------------------------------------------------------------------------------- CLI helpers
def cli(profile: str, args: list[str], *, json_out: bool = True, timeout: int = 300) -> tuple[int, str, str]:
    cmd = ["databricks", *args, "--profile", profile]
    if json_out:
        cmd += ["-o", "json"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise SystemExit("Databricks CLI not found on PATH (install it: https://docs.databricks.com/dev-tools/cli)") from None
    return p.returncode, p.stdout, p.stderr


def read(profile: str, args: list[str]) -> tuple[str, object]:
    """('ok', data) · ('missing', None) when the object does not exist · ('error', message) for anything else."""
    rc, out, err = cli(profile, args)
    if rc == 0:
        try:
            return "ok", (json.loads(out) if out.strip() else None)
        except ValueError:
            return "error", "unexpected output from the CLI"
    text = " ".join((err or out or "").split())
    if "profile" not in text.lower() and NOT_FOUND.search(text):
        return "missing", None
    return "error", text[:300] or f"exit code {rc}"


def as_list(data: object) -> list[dict]:
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, list):
                return [x for x in v if isinstance(x, dict)]
    return []


def find(rows: list[dict], key: str, value: str) -> dict | None:
    return next((r for r in rows if r.get(key) == value), None)


def do(label: str, profile: str, args: list[str], *, json_out: bool = False, timeout: int = 1800) -> None:
    """Run one change. An object that is already gone counts as done; any other failure stops the teardown."""
    print(f"  - {label}")
    rc, out, err = cli(profile, args, json_out=json_out, timeout=timeout)
    if rc == 0:
        print("    done")
        return
    text = " ".join((err or out or "").split())
    if "profile" not in text.lower() and NOT_FOUND.search(text):
        print("    already gone")
        return
    raise StepFailed(f"{label}: {text[:400] or f'exit code {rc}'}")


# ----------------------------------------------------------------------------------------------- the check
def scan(ctx: Ctx) -> list[Item]:
    """Read-only (GET-style calls only). Every demo object gets one line: EXISTS, GONE, UNKNOWN or FOREIGN."""
    p = ctx.profile
    items: list[Item] = []

    st, data = read(p, ["apps", "list"])
    for name in APPS:
        if st != "ok":
            items.append(Item("app", name, "UNKNOWN", APP_BILLS, str(data)))
            continue
        app = find(as_list(data), "name", name)
        if app is None:
            items.append(Item("app", name, "GONE"))
        else:
            app_state = (app.get("app_status") or {}).get("state", "?")
            compute = (app.get("compute_status") or {}).get("state", "?")
            items.append(Item("app", name, "EXISTS", APP_BILLS, f"app {app_state}, compute {compute}", {"app_state": app_state}))

    st, data = read(p, ["jobs", "list"])
    for name in JOBS:
        if st != "ok":
            items.append(Item("job", name, "UNKNOWN", NO_IDLE, str(data)))
            continue
        job = find([(j.get("settings") or {}) | {"job_id": j.get("job_id")} for j in as_list(data)], "name", name)
        if job is None:
            items.append(Item("job", name, "GONE"))
        else:
            pause = ((job.get("schedule") or {}).get("pause_status")) or "no schedule"
            items.append(Item("job", name, "EXISTS", NO_IDLE, f"schedule {pause}", {"id": job["job_id"]}))

    st, data = read(p, ["pipelines", "list-pipelines"])
    if st != "ok":
        items.append(Item("pipeline", PIPELINE, "UNKNOWN", NO_IDLE, str(data)))
    else:
        pipe = find(as_list(data), "name", PIPELINE)
        if pipe is None:
            items.append(Item("pipeline", PIPELINE, "GONE"))
        else:
            items.append(Item("pipeline", PIPELINE, "EXISTS", NO_IDLE, "triggered: compute only during updates",
                              {"id": pipe["pipeline_id"]}))

    st, data = read(p, ["postgres", "get-project", f"projects/{LAKEBASE_PROJECT}"])
    if st == "error":
        items.append(Item("lakebase project", LAKEBASE_PROJECT, "UNKNOWN", NO_IDLE, str(data)))
    elif st == "missing":
        items.append(Item("lakebase project", LAKEBASE_PROJECT, "GONE"))
    else:
        items.append(Item("lakebase project", LAKEBASE_PROJECT, "EXISTS", NO_IDLE, "storage here, compute below"))
    if st != "error":
        st, data = read(p, ["postgres", "get-endpoint", ctx.endpoint_path])
        if st == "ok":
            status = (data or {}).get("status") or {}
            spec = (data or {}).get("spec") or {}
            state = status.get("current_state") or status.get("state") or "state unknown"
            note = f"compute {state}" + (", disabled" if spec.get("disabled") else "")
            note += ", min 0.5 CU, no suspend timeout set by the bundle"
            items.append(Item("lakebase compute", LAKEBASE_ENDPOINT, "EXISTS", LAKEBASE_BILLS, note,
                              {"disabled": bool(spec.get("disabled"))}))
        elif st == "missing":
            items.append(Item("lakebase compute", LAKEBASE_ENDPOINT, "GONE"))
        else:
            items.append(Item("lakebase compute", LAKEBASE_ENDPOINT, "UNKNOWN", LAKEBASE_BILLS, str(data)))

    for t in SYNCED_TABLES:
        name = f"{LAKEBASE_CATALOG}.serving.{t}"
        st, data = read(p, ["postgres", "get-synced-table", f"synced_tables/{name}"])
        if st == "ok":
            items.append(Item("synced table", name, "EXISTS", NO_IDLE, "snapshot, refreshed on demand"))
        elif st == "missing":
            items.append(Item("synced table", name, "GONE"))
        else:
            items.append(Item("synced table", name, "UNKNOWN", NO_IDLE, str(data)))

    st, data = read(p, ["postgres", "list-cdf-configs", ctx.db_path])
    for cid in CDF_CONFIGS:
        if st == "error":
            items.append(Item("lakehouse sync", cid, "UNKNOWN", NO_IDLE, str(data)))
            continue
        rows = as_list(data) if st == "ok" else []
        row = next((r for r in rows if str(r.get("name", "")).endswith(f"/cdf-configs/{cid}")), None)
        if row is None:
            items.append(Item("lakehouse sync", cid, "GONE"))
        else:
            items.append(Item("lakehouse sync", cid, "EXISTS", NO_IDLE, "", {"name": row["name"]}))

    st, data = read(p, ["postgres", "get-catalog", f"catalogs/{LAKEBASE_CATALOG}"])
    if st == "ok":
        items.append(Item("lakebase UC catalog", LAKEBASE_CATALOG, "EXISTS"))
    elif st == "missing":
        items.append(Item("lakebase UC catalog", LAKEBASE_CATALOG, "GONE"))
    else:
        items.append(Item("lakebase UC catalog", LAKEBASE_CATALOG, "UNKNOWN", NO_IDLE, str(data)))

    st, data = read(p, ["catalogs", "get", CATALOG])
    if st == "ok":
        comment = str((data or {}).get("comment") or "")
        ours = "Viewo" in comment or ((data or {}).get("properties") or {}).get("data_classification") == "synthetic"
        items.append(Item("UC catalog", CATALOG, "EXISTS" if ours else "FOREIGN", NO_IDLE,
                          "schemas, tables, volumes, models, model services, registries"
                          if ours else "exists but its comment does not match this demo: not touched"))
    elif st == "missing":
        items.append(Item("UC catalog", CATALOG, "GONE"))
    else:
        items.append(Item("UC catalog", CATALOG, "UNKNOWN", NO_IDLE, str(data)))

    st, data = read(p, ["vector-search-endpoints", "get-endpoint", VS_ENDPOINT])
    if st == "ok":
        items.append(Item("AI Search endpoint", VS_ENDPOINT, "EXISTS", VS_BILLS, "STANDARD endpoint, no scale to zero"))
    elif st == "missing":
        items.append(Item("AI Search endpoint", VS_ENDPOINT, "GONE"))
    else:
        items.append(Item("AI Search endpoint", VS_ENDPOINT, "UNKNOWN", VS_BILLS, str(data)))

    st, data = read(p, ["vector-search-indexes", "get-index", VS_INDEX])
    if st == "ok":
        items.append(Item("AI Search index", VS_INDEX, "EXISTS", NO_IDLE, "billed through the endpoint"))
    elif st == "missing":
        items.append(Item("AI Search index", VS_INDEX, "GONE"))
    else:
        items.append(Item("AI Search index", VS_INDEX, "UNKNOWN", NO_IDLE, str(data)))

    for name in MODEL_SERVICES:
        full = f"{CATALOG}.ai.{name}"
        st, data = read(p, ["api", "get", f"/api/2.1/unity-catalog/model-services/{full}"])
        if st == "ok":
            items.append(Item("model service", full, "EXISTS", NO_IDLE, "pay per token, no idle cost"))
        elif st == "missing":
            items.append(Item("model service", full, "GONE"))
        else:
            items.append(Item("model service", full, "UNKNOWN", NO_IDLE, str(data)))

    st, data = read(p, ["genie", "list-spaces", "--page-size", "1000"])
    if st != "ok":
        items.append(Item("Genie space", GENIE_SPACE, "UNKNOWN", NO_IDLE, str(data)))
    else:
        space = find(as_list(data), "title", GENIE_SPACE)
        if space is None:
            items.append(Item("Genie space", GENIE_SPACE, "GONE"))
        else:
            items.append(Item("Genie space", GENIE_SPACE, "EXISTS", NO_IDLE, "", {"id": space["space_id"]}))

    st, data = read(p, ["lakeview", "list", "--page-size", "1000"])
    if st != "ok":
        items.append(Item("dashboard", DASHBOARD, "UNKNOWN", NO_IDLE, str(data)))
    else:
        dash = find(as_list(data), "display_name", DASHBOARD)
        if dash is None:
            items.append(Item("dashboard", DASHBOARD, "GONE"))
        else:
            items.append(Item("dashboard", DASHBOARD, "EXISTS", NO_IDLE, "", {"id": dash["dashboard_id"]}))

    st, data = read(p, ["alerts-v2", "list-alerts", "--page-size", "1000"])
    alerts = as_list(data) if st == "ok" else []
    for name in ALERTS:
        if st != "ok":
            items.append(Item("SQL alert", name, "UNKNOWN", NO_IDLE, str(data)))
            continue
        alert = find(alerts, "display_name", name)
        if alert is None:
            items.append(Item("SQL alert", name, "GONE"))
        else:
            items.append(Item("SQL alert", name, "EXISTS", NO_IDLE, "paused in the bundle", {"id": alert["id"]}))

    st, data = read(p, ["experiments", "get-by-name", ctx.experiment])
    if st == "ok":
        exp = (data or {}).get("experiment", data) or {}
        if str(exp.get("lifecycle_stage", "active")).lower() == "deleted":
            items.append(Item("MLflow experiment", ctx.experiment, "GONE", note="soft-deleted"))
        else:
            items.append(Item("MLflow experiment", ctx.experiment, "EXISTS", NO_IDLE, "traces are Delta tables in UC",
                              {"id": exp.get("experiment_id", "")}))
    elif st == "missing":
        items.append(Item("MLflow experiment", ctx.experiment, "GONE"))
    else:
        items.append(Item("MLflow experiment", ctx.experiment, "UNKNOWN", NO_IDLE, str(data)))

    st, data = read(p, ["workspace", "get-status", ctx.workspace_path])
    if st == "ok":
        items.append(Item("workspace folder", ctx.workspace_path, "EXISTS", NO_IDLE, "bundle folder: synced files and remote state, if any"))
    elif st == "missing":
        items.append(Item("workspace folder", ctx.workspace_path, "GONE"))
    else:
        items.append(Item("workspace folder", ctx.workspace_path, "UNKNOWN", NO_IDLE, str(data)))

    st, data = read(p, ["secrets", "list-scopes"])
    if st != "ok":
        items.append(Item("secret scope", SECRET_SCOPE, "UNKNOWN", NO_IDLE, str(data)))
    elif find(as_list(data), "name", SECRET_SCOPE) is None:
        items.append(Item("secret scope", SECRET_SCOPE, "GONE"))
    else:
        items.append(Item("secret scope", SECRET_SCOPE, "EXISTS", NO_IDLE, "holds azure-speech-key",
                          keep=ctx.keep_scope))

    # Local cache of a bundle deployment. It may belong to another workspace, so it is informational and only removed
    # together with this profile's bundle folder (see delete_all).
    items.append(Item("local bundle state", str(ctx.local_state.relative_to(REPO)),
                      "LOCAL" if ctx.local_state.is_dir() else "GONE", NO_IDLE,
                      "cache of a bundle deploy; not counted, may belong to another workspace"))
    return items


def present(items: list[Item], kind: str, name: str) -> Item | None:
    return next((i for i in items if i.kind == kind and i.name == name and i.state == "EXISTS"), None)


def print_table(items: list[Item]) -> None:
    width = max(len(i.name) for i in items) if items else 10
    for i in items:
        tag = "KEPT  " if i.keep else i.state.ljust(6)
        if i.state == "GONE":
            print(f"  GONE    {i.kind:<20} {i.name}")
        elif i.state == "LOCAL":
            print(f"  LOCAL   {i.kind:<20} {i.name}  ({i.note})")
        elif i.state == "UNKNOWN":
            print(f"  UNKNOWN {i.kind:<20} {i.name:<{width}}  could not check: {i.note}")
        elif i.state == "FOREIGN":
            print(f"  FOREIGN {i.kind:<20} {i.name:<{width}}  {i.note}")
        else:
            bills = i.bills if i.bills != NO_IDLE else "no"
            extra = f" ({i.note})" if i.note else ""
            print(f"  {tag}  {i.kind:<20} {i.name:<{width}}  bills while idle: {bills}{extra}")


def summarize(items: list[Item]) -> tuple[list[Item], list[Item], list[Item]]:
    found = [i for i in items if i.state == "EXISTS" and not i.keep]  # LOCAL is informational
    unknown = [i for i in items if i.state == "UNKNOWN"]
    billers = [i for i in found if i.bills != NO_IDLE]
    return found, unknown, billers


def report(items: list[Item]) -> None:
    found, unknown, billers = summarize(items)
    print()
    print(f"Demo objects still present: {len(found)} · could not check or refused: {len(unknown)}")
    if billers:
        print("Bills while idle: " + ", ".join(i.name for i in billers))
    print("Not touched: the SQL warehouse 'Serverless Starter Warehouse' (the demo looks it up, it does not create it).")
    print("The AI Search endpoint has no stop: it bills until it is deleted (the default teardown removes it).")


# ----------------------------------------------------------------------------------------------- changes
def delete_all(ctx: Ctx, items: list[Item]) -> None:
    p = ctx.profile
    for name in APPS:
        if present(items, "app", name):
            do(f"delete app {name}", p, ["apps", "delete", name])
    for name in JOBS:
        it = present(items, "job", name)
        if it:
            do(f"delete job {name}", p, ["jobs", "delete", str(it.extra["id"])])
    for name in ALERTS:
        it = present(items, "SQL alert", name)
        if it:
            do(f"delete SQL alert {name}", p, ["alerts-v2", "trash-alert", str(it.extra["id"]), "--purge"])
    it = present(items, "dashboard", DASHBOARD)
    if it:
        do(f"trash dashboard {DASHBOARD}", p, ["lakeview", "trash", str(it.extra["id"])])
    it = present(items, "Genie space", GENIE_SPACE)
    if it:
        do(f"trash Genie space {GENIE_SPACE}", p, ["genie", "trash-space", str(it.extra["id"])])
    if present(items, "AI Search index", VS_INDEX):
        do(f"delete AI Search index {VS_INDEX}", p, ["vector-search-indexes", "delete-index", VS_INDEX])
    if present(items, "AI Search endpoint", VS_ENDPOINT):
        do(f"delete AI Search endpoint {VS_ENDPOINT}", p, ["vector-search-endpoints", "delete-endpoint", VS_ENDPOINT])
    for name in MODEL_SERVICES:
        full = f"{CATALOG}.ai.{name}"
        if present(items, "model service", full):
            do(f"delete model service {full}", p, ["api", "delete", f"/api/2.1/unity-catalog/model-services/{full}"])
    for t in SYNCED_TABLES:
        name = f"{LAKEBASE_CATALOG}.serving.{t}"
        if present(items, "synced table", name):
            do(f"delete synced table {name}", p, ["postgres", "delete-synced-table", f"synced_tables/{name}"])
    for cid in CDF_CONFIGS:
        it = present(items, "lakehouse sync", cid)
        if it:
            do(f"delete Lakehouse Sync config {cid} (drops its ops.lb_* tables)", p,
               ["postgres", "delete-cdf-config", it.extra["name"], "--force"])
    if present(items, "lakebase UC catalog", LAKEBASE_CATALOG):
        do(f"delete Lakebase UC catalog {LAKEBASE_CATALOG}", p, ["postgres", "delete-catalog", f"catalogs/{LAKEBASE_CATALOG}"])
    if present(items, "lakebase project", LAKEBASE_PROJECT):
        do(f"purge Lakebase project {LAKEBASE_PROJECT}", p,
           ["postgres", "delete-project", f"projects/{LAKEBASE_PROJECT}", "--purge"])
    it = present(items, "pipeline", PIPELINE)
    if it:
        do(f"delete pipeline {PIPELINE}", p, ["pipelines", "delete", str(it.extra["id"])])
    it = present(items, "MLflow experiment", ctx.experiment)
    if it:
        # A soft-deleted experiment keeps its name, so rename it first (same as docs/OPERATIONS.md).
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        do("rename experiment to free its name", p,
           ["experiments", "update-experiment", str(it.extra["id"]), "--new-name", f"{ctx.experiment}-deleted-{stamp}"])
        do(f"delete MLflow experiment {ctx.experiment}", p, ["experiments", "delete-experiment", str(it.extra["id"])])
    if present(items, "UC catalog", CATALOG):
        do(f"delete UC catalog {CATALOG} with its schemas, tables, volumes, models and functions", p,
           ["catalogs", "delete", CATALOG, "--force"])
    it = present(items, "secret scope", SECRET_SCOPE)
    if it and not it.keep:
        do(f"delete secret scope {SECRET_SCOPE}", p, ["secrets", "delete-scope", SECRET_SCOPE])
    if present(items, "workspace folder", ctx.workspace_path):
        do("delete the bundle folder in the workspace", p, ["workspace", "delete", ctx.workspace_path, "--recursive"])
        if ctx.local_state.is_dir():  # the cache of this very deployment, now that its remote state is gone
            print(f"  - remove local bundle cache {ctx.local_state.relative_to(REPO)}")
            shutil.rmtree(ctx.local_state)
            print("    done")


def stop_idle(ctx: Ctx, items: list[Item]) -> None:
    p = ctx.profile
    for name in APPS:
        it = present(items, "app", name)
        if it and it.extra.get("app_state") != "STOPPED":
            do(f"stop app {name}", p, ["apps", "stop", name], timeout=900)
    lb = present(items, "lakebase compute", LAKEBASE_ENDPOINT)
    if lb and not lb.extra.get("disabled"):
        # Disabling restricts connections and suspends the compute. Data stays. Re-enable with the same command and
        # "disabled": false, then start the apps again (see README, "Clean up").
        do(f"disable Lakebase compute {ctx.endpoint_path}", p,
           ["postgres", "update-endpoint", ctx.endpoint_path, "spec.disabled", "--json", '{"spec": {"disabled": true}}'])


# ----------------------------------------------------------------------------------------------- main
def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Teardown for the Viewo agentic care demo. Usually run through scripts/teardown.sh.")
    ap.add_argument("profile", help="Databricks CLI profile of the workspace")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="read-only: list what exists and what bills while idle")
    mode.add_argument("--stop-only", action="store_true", help="stop apps and Lakebase compute, delete nothing")
    ap.add_argument("--yes", action="store_true", help="skip the typed DELETE confirmation")
    ap.add_argument("--keep-secret-scope", action="store_true", help="keep the viewo-care secret scope")
    ap.add_argument("--target", default="dev", help="bundle target used at deploy time (default dev)")
    a = ap.parse_args(argv)

    st, data = read(a.profile, ["current-user", "me"])
    if st != "ok":
        print(f"Could not reach the workspace with profile '{a.profile}': {data}", file=sys.stderr)
        return EXIT_ABORT
    me = str((data or {}).get("userName", ""))
    if not me:
        print(f"Could not read the user name for profile '{a.profile}': the experiment path cannot be built.", file=sys.stderr)
        return EXIT_ABORT
    ctx = Ctx(profile=a.profile, target=a.target, me=me, keep_scope=a.keep_secret_scope)

    if a.dry_run:
        print(f"Dry run (read-only). Profile '{a.profile}', target '{a.target}'. Nothing will be changed.")
        items = scan(ctx)
        print_table(items)
        found, unknown, _ = summarize(items)
        report(items)
        foreign = [i for i in items if i.state == "FOREIGN"]
        if unknown:
            print("\nSome checks could not be completed, so this is not a clean result. Fix the error above and run again.")
            return EXIT_ABORT
        if foreign:
            print(f"\n'{CATALOG}' exists but is not this demo's catalog. Nothing here would be deleted; check it by hand.")
            return EXIT_ABORT
        if found:
            print("\nDemo objects are still in this workspace. Run without --dry-run to remove them.")
            return EXIT_FOUND
        print("\nNothing found: no demo object is left in this workspace.")
        return EXIT_OK

    items = scan(ctx)
    print_table(items)
    found, unknown, billers = summarize(items)
    if unknown:
        print("\nRefusing to change anything: some checks could not be completed. Fix the error above and run again.")
        return EXIT_ABORT
    if any(i.state == "FOREIGN" for i in items):
        print(f"\nRefusing to change anything: '{CATALOG}' exists but is not this demo's catalog (its comment does not say Viewo).")
        print("Nothing was deleted. Check that catalog by hand before running this again.")
        return EXIT_ABORT

    if a.stop_only:
        if not found:
            print("\nNothing to stop.")
            return EXIT_OK
        print(f"\nStopping idle billers ({len(billers)}). No data is deleted.")
        try:
            stop_idle(ctx, items)
        except StepFailed as e:
            print(f"\nStopped with an error: {e}", file=sys.stderr)
            return EXIT_LEFT
        print("\nStopped. The AI Search endpoint (if present) and the SQL warehouse are not stopped by this script.")
        print("To run the demo again: re-enable the Lakebase compute (spec.disabled false), then start both apps.")
        return EXIT_OK

    if not found:
        print("\nNothing to delete. The demo is not deployed in this workspace.")
        report(items)
        return EXIT_OK

    print("\nThe objects above (EXISTS) will be deleted permanently. The data in them is gone afterwards, including traces,")
    print("evaluations, the churn model and the Lakehouse Sync history. The SQL warehouse is not touched.")
    if not a.yes:
        if not sys.stdin.isatty():
            print("No terminal to ask on. Re-run with --yes to delete without the prompt.", file=sys.stderr)
            return EXIT_ABORT
        try:
            typed = input("Type DELETE to continue: ").strip()
        except EOFError:
            typed = ""
        if typed != "DELETE":
            print("Not confirmed. Nothing was deleted.")
            return EXIT_ABORT

    print("\nDeleting in dependency order (apps, jobs, alerts, dashboard, Genie, AI Search, model services, Lakebase, pipeline,")
    print("experiment, catalog, secret scope, workspace folder, local state). Objects that are already gone are skipped.")
    try:
        delete_all(ctx, items)
    except StepFailed as e:
        print(f"\nStopped with an error. Nothing after this step ran. Fix the cause and run the same command again:\n  {e}",
              file=sys.stderr)
        items = scan(ctx)
        print_table(items)
        report(items)
        return EXIT_LEFT

    print("\nFinal check (read-only, same as --dry-run):")
    items = scan(ctx)
    print_table(items)
    left, unknown, _ = summarize(items)
    report(items)
    if unknown:
        print("\nCould not finish the final check. Run this script again with --dry-run to see the error.")
        return EXIT_ABORT
    if left:
        print("\nSome objects are still there. Run the same command again, or remove them by hand (listed above).")
        return EXIT_LEFT
    kept = [i.name for i in items if i.keep and i.state == "EXISTS"]
    if kept:
        print(f"\nDone. Every demo object is gone except what you kept: {', '.join(kept)}. Nothing else is left.")
    else:
        print("\nDone. Every demo object is gone. Nothing in this workspace still bills for the demo.")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
