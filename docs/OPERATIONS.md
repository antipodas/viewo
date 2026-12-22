# Operations: demo day, deploy and reset

This is the runbook for the people who run the demo, or who deploy the bundle into a workspace. Placeholders such as
`<target>`, `<profile>` and `<warehouse-id>` stand for your own values. The README has the verified order.

## Demo day: start from a known state

The story is time-relative. The golden customer's WiFi fails "last night at 9:07 pm" (event `WLAN_RADIO_INIT_FAILED` at 21:07 UTC,
which is 9:07 pm in Irish time from the last Sunday of October to March, and 10:07 pm in summer). Router telemetry, the open known
issue and the area incidents are anchored to a date. On any other day the agent would say "since the 20th of October" instead of
"last night". Conversations also leave records behind (refund claims, tickets, reboots, sessions). Two operations fix both.

| Operation | What it does | What it does not touch | Time |
|---|---|---|---|
| **Reset the demo to zero** | deletes every claim, ticket and remote action (`bss_ops.*`, via the MCP supervisor tool `ops_reset_demo`) and every session, live conversation and agent step (`agent_state.*`) | MLflow traces, evaluation results and the Lakehouse Sync history in Unity Catalog (the audit trail survives the reset) | seconds |
| **Reset and load data for a day** | the reset, then job `viewo-demo-prepare`: rewrites `network/telemetry/`, `known_issues/` and `incidents/` in the landing volume for that day (`data_gen/network.py`), runs a selective pipeline update and re-syncs the Lakebase serving tables | customers, bills, CDRs, PDFs, contact history and the AI pilot history | about 4 to 5 minutes |

**From the app:** open the *Demo control* tab. A banner says whether the data is ready for today (the golden router's WiFi failure
must be yesterday). Pick the day, press **Reset and load data for this day** and wait for both job steps to finish. Both actions ask
for confirmation and are only allowed to the presenters listed in `VIEWO_DEMO_ADMINS` (by default the user who deployed the bundle; the
caller is identified by the `X-Forwarded-Email` header that the Apps proxy sets). Every action is logged as an `AUDIT` line.
Refunds are idempotent per call record, so a rehearsal never double-credits, but after one rehearsal the golden call says the refund is
already being credited until you reset.

**From a terminal** (same job, same result):

```bash
export DATABRICKS_CONFIG_PROFILE=<profile>
databricks bundle run viewo_demo_prepare -t <target> --params anchor=2026-10-28   # the day of the demo; empty means today (Europe/Dublin)
.venv/bin/python scripts/attach_service_policies.py --dry-run                     # gateway policies still attached
.venv/bin/python tools/remote_test.py                                             # one warm-up call
```

Then reset the demo to zero in the app, or skip it: a fresh call never sees another call's reboot because side effects are scoped
to the conversation, but the Governance tab and the claims list only start clean after a reset.

**When:** the day before, or at least one hour before the session. The job re-anchors to the date you pass, so running it the
evening before with tomorrow's date is fine. If the month changes, the "latest bill" stays the one `data_gen` generated. Only the
network data is re-anchored. A full regeneration (`data_gen/generate.py --anchor <YYYY-MM-DD>`, upload, then the daily job with a
full refresh) is only needed to rebuild the dataset from scratch.

## Deploy from scratch

Prerequisites: a workspace with Unity Catalog, serverless compute (jobs, pipelines, SQL), Lakebase Autoscaling, Unity AI Gateway
model services, AI Search, Databricks Apps and Genie. You need workspace admin rights, or permission to create a catalog. Voice needs
an Azure AI Speech resource (text chat works without it). Check that the models in the routing table exist in `system.ai` and that the
embedding endpoint `databricks-qwen3-embedding-0-6b` is served:

```bash
databricks registered-models list --catalog-name system --schema-name ai --profile <profile>
```

**0. Workspace values.** Nothing per-workspace is committed. The workspace comes from the CLI profile, `warehouse_id` is looked up by name (override with `BUNDLE_VAR_warehouse_id`) and `experiment_id` is `BUNDLE_VAR_experiment_id` (set after `tools/setup_mlflow.py`). The MCP app URL is found by name at runtime. Deployment state is kept per target in `.databricks/bundle/<target>/`. A second workspace needs its own profile and its own `viewo_care` names, or a copy of the `dev` target in `databricks.yml` with a different `catalog` variable. The bundle sets the parent folder of the Genie, dashboard and alert resources to the bundle root, so nothing depends on a home folder.

```bash
export DATABRICKS_CONFIG_PROFILE=<profile>; T=<target>
uv venv .venv --python 3.11 && uv pip install --python .venv/bin/python -r requirements-dev.txt
# Voice key: create a secret scope and store the Speech key in it (the key is never printed).
databricks secrets create-scope viewo-care --profile <profile>
# the key is read from stdin when --string-value is omitted, so it never appears in the shell history
echo -n "<speech-key>" | databricks secrets put-secret viewo-care azure-speech-key --profile <profile>
```

**1. Data and build artefacts.** The anchor is the demo day.

```bash
.venv/bin/python data_gen/generate.py --anchor <YYYY-MM-DD>     # writes out/landing (not versioned)
(cd frontend && npm install && npm run build)                    # writes apps/care_agent/static
.venv/bin/python gateway/render_model_services.py                # must leave resources/04_ai_gateway.yml unchanged
```

**2. First deploy, run twice.** The first pass has expected errors: the synced tables and the AI Search index (no gold tables yet),
Genie (its tables do not exist), and the agent app and grants (they depend on Genie). The second pass creates what the first one
could not, such as the model services and the MCP app. If a create returned `499 CANCELLED` and the next deploy says
`409 ALREADY_EXISTS`, the object was created. Bind it instead of deleting it, for example with
`databricks bundle deployment bind <resource> <full-name> -t $T --profile <profile> --auto-approve`.

```bash
databricks bundle deploy -t $T --profile <profile> --auto-approve
databricks bundle deploy -t $T --profile <profile> --auto-approve
databricks fs cp -r out/landing dbfs:/Volumes/viewo_care/raw/landing --profile <profile>
databricks bundle run viewo_care_lakehouse -t $T --profile <profile>     # bronze, silver, gold (about 11 minutes)
```

**3. Unity Catalog objects, experiment, churn model, first drift check.**

```bash
export DATABRICKS_CONFIG_PROFILE=<profile> WAREHOUSE_ID=<warehouse-id> DATABRICKS_WAREHOUSE_ID=<warehouse-id> MLFLOW_DISABLE_AGENT_HINT=1
.venv/bin/python tools/run_sql.py sql/10_ai_factory_registries.sql sql/20_governance.sql sql/40_service_policies.sql sql/05_bootstrap_from_scratch.sql
.venv/bin/python tools/setup_mlflow.py          # prints the experiment id: put it in the target's experiment_id
.venv/bin/python notebooks/04_churn_model.py    # the churn model is registered with the champion alias
RETRIGGER=0 .venv/bin/python notebooks/05_quality_drift.py
```

**4. Second deploy.** The synced tables snapshot immediately, the AI Search endpoint and index take about 15 minutes, and then Genie,
the agent app and the grants are created. Repeat until the bundle reports no changes. Grants with an app principal can keep showing as
changed, which is harmless.

```bash
databricks bundle deploy -t $T --profile <profile> --auto-approve
```

**5. Daily job and benchmark.** On a fresh workspace the first serverless runs can sit queued for about 8 minutes. `evaluate_agents`
fails with "dataset is empty" until there are traces, which is expected. Re-run it in step 8.

```bash
databricks bundle run viewo_care_daily -t $T --profile <profile> &
databricks bundle run viewo_care_benchmark -t $T --profile <profile> &
```

**6. Start the apps and wire Lakebase.** Each app service principal creates and owns its Postgres schema. Enabling Lakehouse Sync
restarts the Lakebase compute, so always restart both apps afterwards. Otherwise the pools hold dead connections.

```bash
databricks bundle run bss_oss_mcp -t $T --profile <profile> && databricks bundle run care_agent -t $T --profile <profile>
.venv/bin/python scripts/lakebase_setup.py      # row-level security role for the MCP app, Lakehouse Sync configs
databricks bundle run bss_oss_mcp -t $T --profile <profile> && databricks bundle run care_agent -t $T --profile <profile>
.venv/bin/python tools/rls_probe.py             # expect 13/13 checks passed
```

**7. Gateway service policies.** Re-run this after any deploy that touches a model service, because an update resets the policies.

```bash
.venv/bin/python scripts/attach_service_policies.py          # add --dry-run to only check
```

**8. Verify.** The tools find the app URL, the Genie space and the warehouse in the target workspace by name. A 502 right after an
app restart means the app is still starting, so retry after about 10 seconds.

```bash
.venv/bin/python tools/remote_test.py                        # golden four-turn call: refund, reboot, ticket
.venv/bin/python tools/traffic.py                            # scenarios that produce traces for the evaluation
.venv/bin/python tools/run_sql.py sql/30_observability_views.sql   # live views replace the bootstrap placeholders
.venv/bin/python tools/ask_genie.py "How much have customers been over-billed by the legacy rating code, by region?"
.venv/bin/python -m pytest -q tests
```

**9. Start from zero.** In the app, open Demo control and press *Reset the demo to zero*, or call `POST /api/demo/reset` as a presenter.

Job ids come from `databricks bundle summary -t $T --profile <profile>`.

Notes. `sql/30_observability_views.sql` needs the `ops.lb_*_history` tables, which only exist once both apps run. The Genie space is
a dependency of the agent app and refuses to be created while any of its tables is missing. `sql/05_bootstrap_from_scratch.sql`
breaks that cycle with empty placeholder views, and step 8 replaces them.

**Teardown:** `scripts/teardown.sh <profile> --dry-run` checks what is left (read-only), and `scripts/teardown.sh <profile>` deletes
it. The script removes every object by name, in dependency order, then checks again. `databricks bundle destroy` alone is not enough:
it does not know the Lakebase project, its synced tables and Lakehouse Sync configs, the MLflow experiment, the AI Gateway model
services, or the objects that the notebooks, SQL files and setup scripts create at runtime. The Lakebase project needs `--purge`, and
the experiment is renamed before it is deleted so its name is free again. The secret scope is removed too, unless you pass
`--keep-secret-scope`. The README's "Clean up" section has the details.

## Iterating on an existing workspace

```bash
export DATABRICKS_CONFIG_PROFILE=<profile>; T=<target>
.venv/bin/python -m pytest -q tests                                     # no network needed
(cd frontend && npx tsc -b && npx vite build)                           # if the UI changed
.venv/bin/python gateway/render_model_services.py                       # if the routing table changed
databricks bundle validate -t $T && databricks bundle deploy -t $T
databricks bundle run bss_oss_mcp -t $T && databricks bundle run care_agent -t $T   # redeploy app code
.venv/bin/python scripts/attach_service_policies.py --dry-run
.venv/bin/python tools/remote_test.py
```
