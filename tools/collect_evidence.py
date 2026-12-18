"""Collect execution evidence from the DEPLOYED build into evidence/run_<date>/ — raw outputs, never retyped.

Written for a reader who only has the repository: every file is Markdown that starts with WHAT THE SYSTEM RETURNED (result rows,
transcripts, traces, verdicts, command output) and only then shows the query or command that produced it. Full raw outputs
(CSV / JSONL / exported notebook HTML) are kept next to them in raw/ and notebooks/.

Sections (run all, or pick with --only):
  env        workspace, git commit, deployed apps, bundle resource ids
  pipeline   Lakeflow updates, rows written per flow, data-quality expectations (passed / dropped), quarantine
  tables     row counts per medallion table; document-AI extraction of the golden bill
  serving    Lakebase synced tables (golden customer as the MCP server reads it) + gateway inference tables
  e2e        golden call on the deployed app: transcript + every SSE event; its MLflow traces and spans in UC; the claim written to
             Lakebase and streamed back to UC by Lakehouse Sync
  rls        row-level security probe on the deployed MCP server (tools/rls_probe.py)
  traffic    realistic + adversarial scenarios incl. another customer's account and a high-churn-risk caller (tools/traffic.py)
  probe      labelled Jailbreak-policy probe on the gateway (tools/policy_probe.py)
  eval       run the evaluation task of the daily job, then export every judge / scorer verdict with its rationale from UC
  churn      churn propensity model: MLflow runs, UC versions + champion alias, gate decisions, scores, retention follow-ups
  drift      quality drift monitor: latest checks, the drill that retriggered the benchmark, the SQL alert
  jobs       recent job runs + the executed notebooks exported as HTML (with their outputs)
  genie      Genie answers to the certified questions, with the generated SQL and result rows
  governance grants of the app service principal, PII tags, column masks
  business   the queries behind the business-case numbers (containment, over-billing, KI-117 exposure, baseline)
  tests      pytest -v

Usage: export DATABRICKS_CONFIG_PROFILE=<profile>; .venv/bin/python tools/collect_evidence.py [--only e2e eval] [--date 2026-10-22]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import httpx
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.jobs import ViewsToExport
from databricks.sdk.service.sql import StatementState

ROOT = Path(__file__).resolve().parent.parent
APP_URL = "https://<your-app-url>"
WAREHOUSE_ID = os.getenv("WAREHOUSE_ID", "<warehouse-id>")
PIPELINE = "viewo-care-lakehouse"
GOLDEN_CALL = ["Hi, my last bill is higher than the previous ones and I don't understand why. Oh, and my WiFi hasn't been working since yesterday evening. What's going on?",
               "Of course, my DNI is 7 1 2 3 4 2 1 7 C.", "Sure, my PIN is 4 8 1 7.", "Yes please, go ahead and reboot it."]

ap = argparse.ArgumentParser()
ap.add_argument("--only", nargs="*")
ap.add_argument("--date", default=date.today().isoformat())
ap.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
args = ap.parse_args()
w = WorkspaceClient(profile=args.profile)
OUT = ROOT / "evidence" / f"run_{args.date}"
RAW = OUT / "raw"
RAW.mkdir(parents=True, exist_ok=True)
STAMP = time.strftime("%Y-%m-%d %H:%M %Z")


# One Markdown file per section ----------------------------------------------------------------------------------------------
class Doc:
    def __init__(self, fname: str, title: str, intro: str):
        self.fname, self.parts = fname, [f"# {title}\n", f"_Collected {STAMP} from the deployed build by `tools/collect_evidence.py`. "
                                                      f"Everything below is output returned by the system; the query or command that "
                                                      f"produced each result follows it._\n", intro + "\n"]

    def add(self, text: str):
        self.parts.append(text + "\n")

    def result(self, title: str, cols, rows, query: str, name: str, show: int = 60, why: str = ""):
        with open(RAW / f"{name}.csv", "w", newline="") as f:
            csv.writer(f).writerows([cols, *rows])
        more = f"\n_{len(rows) - show} more rows in [`raw/{name}.csv`](raw/{name}.csv)._\n" if len(rows) > show else ""
        self.add(f"## {title}\n\n{why + chr(10) + chr(10) if why else ''}**Result: {len(rows)} row{'s' if len(rows) != 1 else ''}** "
                 f"(full output [`raw/{name}.csv`](raw/{name}.csv))\n\n{md_table(cols, rows[:show])}\n{more}\n"
                 f"<details><summary>Query that produced this result</summary>\n\n```sql\n{query.strip()}\n```\n</details>\n")

    def command(self, title: str, cmd: list[str], out: str, code: int, secs: float, lang: str = "text"):
        body = out.strip() if lang == "md" else f"```{lang}\n{out.strip()}\n```"
        self.add(f"## {title}\n\n**Output** (`{' '.join(cmd)}` · exit {code} · {secs:.0f} s):\n\n{body}\n")

    def write(self):
        (OUT / self.fname).write_text("\n".join(self.parts))
        INDEX.append((self.fname, self.parts[0][2:].strip()))


INDEX: list[tuple[str, str]] = []
HEADLINES: list[str] = []


def sql(q: str) -> tuple[list[str], list[list]]:
    r = w.statement_execution.execute_statement(warehouse_id=WAREHOUSE_ID, statement=q, wait_timeout="50s")
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(2)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(f"{r.status.state}: {r.status.error.message if r.status.error else ''}\n{q}")
    cols = [c.name for c in r.manifest.schema.columns]
    rows = list(r.result.data_array or []) if r.result else []
    chunk = r.result.next_chunk_index if r.result else None
    while chunk:
        c = w.statement_execution.get_statement_result_chunk_n(r.statement_id, chunk)
        rows += c.data_array or []
        chunk = c.next_chunk_index
    return cols, rows


def q(doc: Doc, name: str, title: str, query: str, show: int = 60, why: str = "") -> tuple[list[str], list[list]]:
    cols, rows = sql(query)
    doc.result(title, cols, rows, query, name, show, why)
    return cols, rows


def md_table(cols, rows) -> str:
    cell = lambda v: ("" if v is None else str(v)).replace("|", "\\|").replace("\n", " ")[:220]  # noqa: E731
    return "\n".join(["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)] + ["| " + " | ".join(cell(v) for v in r) + " |" for r in rows])


def run(cmd: list[str], timeout: int = 1800, offline: bool = False) -> tuple[str, int, float]:
    t0 = time.time()
    env = {**os.environ, "MLFLOW_DISABLE_AGENT_HINT": "1"}
    if offline:  # unit tests never touch the workspace
        env = {k: v for k, v in env.items() if not k.startswith(("DATABRICKS_", "MLFLOW_TRACKING"))}
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout, env=env)
    out = "\n".join(line for line in (p.stdout + p.stderr).splitlines() if " INFO " not in line and "agent.hint" not in line)
    return out, p.returncode, time.time() - t0


def pipeline_id() -> str:
    return next(p.pipeline_id for p in w.pipelines.list_pipelines(filter=f"name LIKE '{PIPELINE}'"))


# ================================================================================================ sections
def env():
    d = Doc("01_environment.md", "Environment: what is deployed, where, at which commit",
            "The workspace, the two Databricks Apps with their live deployment ids, and every bundle resource id.")
    me = w.current_user.me().user_name
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    apps = {a: w.apps.get(a) for a in ("viewo-care-agent", "viewo-bss-oss-mcp")}
    bundle = json.loads(subprocess.run(["databricks", "bundle", "summary", "-o", "json"], cwd=ROOT, capture_output=True, text=True).stdout or "{}")
    ids = {kind: {k: (v.get("id") or v.get("name")) for k, v in res.items()} for kind, res in bundle.get("resources", {}).items()}
    (RAW / "environment.json").write_text(json.dumps({"workspace": w.config.host, "user": me, "git_commit": sha, "bundle_resources": ids}, indent=2))
    d.add(f"Workspace `{w.config.host}` · collected by `{me}` · git commit `{sha[:10]}`\n")
    d.add("## Deployed apps\n\n" + md_table(["app", "url", "compute", "active deployment", "deployed at"],
          [[n, a.url, a.compute_status.state.value if a.compute_status else None, a.active_deployment.deployment_id if a.active_deployment else None,
            a.active_deployment.create_time if a.active_deployment else None] for n, a in apps.items()]))
    d.add("## Bundle resources (Databricks Asset Bundle `databricks.yml`)\n\n" + md_table(["kind", "resource", "id"],
          [[k, n, i] for k, res in ids.items() for n, i in res.items()]))
    d.write()


def pipeline():
    pid = pipeline_id()
    d = Doc("02_pipeline_run.md", "Lakeflow pipeline: it ran, row counts, data-quality expectations",
            f"Pipeline `{PIPELINE}` (id `{pid}`), read from its own event log with `event_log('{pid}')`.")
    _, ups = q(d, "pipeline_updates", "Pipeline updates", f"""
SELECT origin.update_id, min(timestamp) AS started, max(timestamp) AS ended,
       max_by(details:update_progress:state::string, timestamp) FILTER (WHERE event_type = 'update_progress') AS final_state,
       count_if(event_type = 'flow_progress') AS flow_events
FROM event_log('{pid}') WHERE origin.update_id IS NOT NULL GROUP BY 1 ORDER BY started""")
    HEADLINES.append(f"Lakeflow: {sum(r[3] == 'COMPLETED' for r in ups)}/{len(ups)} pipeline updates COMPLETED → [02_pipeline_run.md](02_pipeline_run.md)")
    q(d, "pipeline_data_quality", "Data-quality expectations, all updates (records passed vs dropped)", f"""
SELECT origin.flow_name AS flow, e.name AS expectation, sum(e.passed_records) AS passed, sum(e.failed_records) AS failed
FROM event_log('{pid}')
LATERAL VIEW explode(from_json(details:flow_progress:data_quality:expectations,
  'array<struct<name:string,dataset:string,passed_records:bigint,failed_records:bigint>>')) x AS e
WHERE event_type = 'flow_progress' GROUP BY 1, 2 ORDER BY failed DESC, flow""")
    q(d, "pipeline_rows_written", "Rows written per flow in the first full update", f"""
WITH first AS (SELECT origin.update_id AS u FROM event_log('{pid}') WHERE event_type = 'flow_progress' ORDER BY timestamp LIMIT 1)
SELECT origin.flow_name AS flow, sum(details:flow_progress:metrics:num_output_rows::bigint) AS rows_written,
       sum(details:flow_progress:data_quality:dropped_records::bigint) AS dropped_records
FROM event_log('{pid}') WHERE event_type = 'flow_progress' AND origin.update_id = (SELECT u FROM first)
GROUP BY 1 HAVING rows_written IS NOT NULL ORDER BY flow""")
    q(d, "pipeline_quarantine", "Quarantine: CRM change rows without a business key (kept, not silently lost)", """
SELECT count(*) AS quarantined_rows, collect_set(op) AS ops, min(source_file) AS source_file FROM viewo_care.silver.customer_rejects""")
    d.write()


def tables():
    d = Doc("03_tables_and_document_ai.md", "Medallion tables (row counts) and Document AI on a PDF bill",
            "Current row count of every bronze / silver / gold table, and what `ai_parse_document` + `ai_extract` read from the golden "
            "customer's PDF bill, with the bounding box of the wrongly charged line.")
    _, rows = sql("SELECT table_schema, table_name FROM viewo_care.information_schema.tables WHERE table_schema IN ('bronze','silver','gold') "
                  "AND table_type <> 'VIEW' AND table_name NOT LIKE '\\_\\_%' ORDER BY 1, 2")
    union = "\nUNION ALL ".join(f"SELECT '{s}' AS layer, '{t}' AS table_name, count(*) AS row_count FROM viewo_care.{s}.{t}" for s, t in rows)
    _, counts = q(d, "table_row_counts", "Row counts per medallion table", union + "\nORDER BY layer, table_name")
    gold = {r[1]: r[2] for r in counts if r[0] == "gold"}
    HEADLINES.append(f"Medallion: {len(counts)} tables; gold.customer_360 {gold.get('customer_360')} rows, gold.billing_cdrs {gold.get('billing_cdrs')} "
                     f"→ [03_tables_and_document_ai.md](03_tables_and_document_ai.md)")
    q(d, "document_ai_golden_bill", "Document AI on the golden customer's September PDF bill", """
SELECT invoice_id, processed_at, extracted:metadata:version::string AS ai_extract_version, extracted:metadata:mode::string AS mode,
       extracted:response:account_holder:value::string AS holder_on_bill, extracted:response:total_eur:value::string AS total_eur,
       extracted:response:out_of_bundle_calls[0]:number_called:value::string AS charged_call_to,
       extracted:response:out_of_bundle_calls[0]:amount_ex_vat_eur:value::string AS charged_ex_vat_eur,
       extracted:response:out_of_bundle_calls[0]:amount_ex_vat_eur:confidence_score::string AS confidence,
       to_json(extracted:metadata:citations[4]) AS citation_bbox_of_that_line
FROM viewo_care.silver.invoice_documents WHERE invoice_id = 'INV-202609-004217'""")
    d.write()


def serving():
    d = Doc("04_lakebase_and_gateway.md", "Lakebase serving layer and Unity AI Gateway inference tables",
            "What the agents read (Lakebase synced tables, row counts and the golden customer as served — DNI and PIN only as hashes) and "
            "every model call as logged by the gateway.")
    q(d, "lakebase_synced_tables", "Lakebase synced tables (Postgres): row counts", """
SELECT 'customer_360' AS synced_table, count(*) AS row_count FROM viewo_care_lakebase.serving.customer_360
UNION ALL SELECT 'billing_invoices', count(*) FROM viewo_care_lakebase.serving.billing_invoices
UNION ALL SELECT 'billing_cdrs', count(*) FROM viewo_care_lakebase.serving.billing_cdrs
UNION ALL SELECT 'router_status', count(*) FROM viewo_care_lakebase.serving.router_status
UNION ALL SELECT 'churn_scores', count(*) FROM viewo_care_lakebase.serving.churn_scores""")
    q(d, "lakebase_golden_customer", "The golden customer in Lakebase (no raw PII: DNI and PIN only as hashes) with the model's churn score", """
SELECT c.customer_id, c.full_name, c.plan_name, c.unlimited_national_calls, left(c.national_id_hash, 12) || '…' AS national_id_hash,
       left(c.pin_hash, 12) || '…' AS pin_hash, c.router_serial, s.churn_risk, s.risk_band, s.model_version
FROM viewo_care_lakebase.serving.customer_360 c LEFT JOIN viewo_care_lakebase.serving.churn_scores s ON s.customer_id = c.customer_id
WHERE c.customer_id = 'CUST-004217'""")
    q(d, "lakebase_golden_router", "The golden router in Lakebase (OSS telemetry the Tech Support agent reads)", """
SELECT * EXCEPT (events_48h_json), left(events_48h_json, 300) AS events_48h_excerpt
FROM viewo_care_lakebase.serving.router_status WHERE router_serial = 'VSH6-004217'""")
    _, gw = q(d, "gateway_inference_tables", "Unity AI Gateway inference tables: every model call per service and served model", """
SELECT 'intent_llm' AS service, destination_model, count(*) AS calls, count_if(status_code = 200) AS ok,
       percentile_approx(latency_ms, 0.5) AS p50_ms, max(event_time) AS last_call FROM viewo_care.observability.intent_llm_payload GROUP BY ALL
UNION ALL SELECT 'orchestrator_llm', destination_model, count(*), count_if(status_code = 200), percentile_approx(latency_ms, 0.5), max(event_time)
  FROM viewo_care.observability.orchestrator_llm_payload GROUP BY ALL
UNION ALL SELECT 'billing_reasoning_llm', destination_model, count(*), count_if(status_code = 200), percentile_approx(latency_ms, 0.5), max(event_time)
  FROM viewo_care.observability.billing_reasoning_llm_payload GROUP BY ALL
UNION ALL SELECT 'wifi_support_llm', destination_model, count(*), count_if(status_code = 200), percentile_approx(latency_ms, 0.5), max(event_time)
  FROM viewo_care.observability.wifi_support_llm_payload GROUP BY ALL
ORDER BY service, calls DESC""")
    HEADLINES.append(f"Unity AI Gateway: {sum(int(r[2]) for r in gw)} logged model calls → [04_lakebase_and_gateway.md](04_lakebase_and_gateway.md)")
    q(d, "gateway_errors_explained", "Non-200 gateway responses by cause (the `thinking` contract — see care/llm.py THINKING_OFF)", """
SELECT service, CASE WHEN event_time >= '2026-10-21T20:44:14Z' THEN 'after the THINKING_OFF fix (deployed 2026-10-21 20:44 UTC)'
                    ELSE 'before the fix' END AS period, destination_model, status_code,
       CASE WHEN response LIKE '%between_tools%' THEN 'thinking=disabled rejected → retried with between_tools'
            WHEN response LIKE '%unknown field%thinking%' THEN 'open-weights model rejects the thinking field → retried without it'
            WHEN status_code = 200 THEN 'ok' ELSE left(response, 80) END AS cause, count(*) AS calls,
       min(event_time) AS first_seen, max(event_time) AS last_seen
FROM (SELECT 'billing_reasoning_llm' AS service, * FROM viewo_care.observability.billing_reasoning_llm_payload
      UNION ALL SELECT 'wifi_support_llm', * FROM viewo_care.observability.wifi_support_llm_payload)
GROUP BY ALL ORDER BY service, period DESC, destination_model, status_code""")
    d.write()


def e2e():
    H = {"Authorization": w.config.authenticate()["Authorization"]}
    events = []
    with httpx.Client(base_url=APP_URL, headers=H, timeout=240) as c:
        reset = c.post("/api/demo/reset", json={"confirm": True}).json()  # a fresh refund, not "already being credited"
        s = c.post("/api/session", json={"channel": "voice"}).json()
        events.append({"type": "session", **s, "reset_before": reset})
        for turn, msg in enumerate(GOLDEN_CALL, 1):
            events.append({"type": "customer_said", "turn": turn, "text": msg})
            with c.stream("POST", "/api/chat", json={"session_id": s["session_id"], "text": msg}) as r:
                for line in r.iter_lines():
                    if line.startswith("data: "):
                        events.append({"turn": turn, **json.loads(line[6:])})
    with open(RAW / "e2e_golden_call_events.jsonl", "w") as f:
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False, default=str) + "\n")
    time.sleep(90)  # traces are exported to the UC tables asynchronously
    e2e_report()


def e2e_report():
    """Transcript + checks against UC, from the committed raw events of the golden call."""
    events = [json.loads(x) for x in (RAW / "e2e_golden_call_events.jsonl").read_text().splitlines()]
    s = events[0]
    d = Doc("05_agent_call_transcript_and_traces.md", "One real call to the deployed agents: transcript, every step, traces in Unity Catalog",
            f"The golden 4-turn call (synthetic customer Alex Byrne) sent to the deployed app {APP_URL}, session `{s.get('session_id')}`. "
            f"Below: what the customer said, what the agents answered, and every model call, tool call, guardrail decision and action "
            f"as streamed by the app ({len(events)} events, all in [`raw/e2e_golden_call_events.jsonl`](raw/e2e_golden_call_events.jsonl)); "
            f"then the same turns read back from Unity Catalog as MLflow traces, their spans, and the refund streamed back by Lakehouse Sync.")
    lines, trace_ids, claims, totals = [f"🤖 **Agent:** {s.get('greeting')}\n"], [], set(), []
    for e in events[1:]:
        t, at = e["type"], f"`{e.get('t', 0) / 1000:5.1f}s`"
        if t == "customer_said":
            lines.append(f"\n### Turn {e['turn']}\n\n👤 **Customer:** {e['text']}\n")
        elif t in ("assistant_interim", "assistant_message") and not e.get("already_spoken"):
            lines.append(f"- {at} 🤖 **Agent:** {e['text']}")
        elif t == "auth":
            lines.append(f"- {at} identity → **{e.get('status')}**")
        elif t == "tool_end":
            lines.append(f"- {at} tool `{e['tool']}` ({e.get('system')}, agent {e.get('agent')}) {e.get('status')} · {e.get('latency_ms')} ms"
                         + (f" · Lakebase {e['lakebase_ms']} ms" if e.get("lakebase_ms") is not None else ""))
        elif t == "llm_end":
            lines.append(f"- {at} model service `{e.get('model_service')}` → served by `{e.get('served_model')}` · {e.get('latency_ms')} ms · "
                         f"{e.get('input_tokens')}+{e.get('output_tokens')} tokens · €{e.get('cost_eur')}")
        elif t in ("guardrail", "action"):
            lines.append(f"- {at} **{t}** {json.dumps({k: v for k, v in e.items() if k not in ('type', 't', 'agent', 'turn')}, ensure_ascii=False, default=str)[:300]}")
        elif t == "turn_end":
            totals.append(e)
            lines.append(f"- {at} **turn end** · {e.get('latency_ms')} ms · €{e.get('cost_eur')} · {e.get('tokens')} tokens · {e.get('steps')} steps")
        if t == "assistant_message" and e.get("trace_id"):
            trace_ids.append(e["trace_id"].rsplit("/", 1)[-1])
        if t == "action":
            claims |= {cl.get("claim_id") for cl in e.get("claims") or []}
    cost = sum(float(x.get("cost_eur") or 0) for x in totals)
    d.add("## Transcript and every step, as streamed by the app\n\n" + "\n".join(lines) + f"\n\n**Call total: {len(totals)} turns · €{cost:.4f} of AI.**\n")
    HEADLINES.append(f"Agent call: {len(totals)} turns on the deployed app, €{cost:.3f} of AI, claims {sorted(claims)} → "
                     f"[05_agent_call_transcript_and_traces.md](05_agent_call_transcript_and_traces.md)")
    ids = ", ".join(f"'{t}'" for t in trace_ids) or "''"
    q(d, "e2e_traces_in_uc", "Those turns as MLflow traces stored in Unity Catalog", f"""
SELECT trace_id, request_time, state, round(execution_duration_ms) AS duration_ms, size(spans) AS spans,
       left(get_json_object(request, '$.user_text'), 90) AS customer_said, left(response, 160) AS agent_replied
FROM viewo_care.observability.viewo_traces_trace_unified WHERE trace_id IN ({ids}) ORDER BY request_time""")
    q(d, "e2e_trace_spans", "Span breakdown of the PIN turn (both specialists in parallel)", f"""
SELECT s.name AS span, round((s.end_time_unix_nano - s.start_time_unix_nano) / 1e6) AS ms, s.status.code AS status
FROM viewo_care.observability.viewo_traces_trace_unified t LATERAL VIEW explode(t.spans) x AS s
WHERE t.trace_id = '{trace_ids[2] if len(trace_ids) > 2 else ''}' ORDER BY s.start_time_unix_nano""")
    cl = ", ".join(f"'{x}'" for x in claims) or "''"
    q(d, "e2e_lakehouse_sync", "The refund claim written to Lakebase, as change rows streamed back to UC by Lakehouse Sync", f"""
SELECT claim_id, customer_id, invoice_id, amount_eur, status, created_by_agent, _pg_change_type, _timestamp
FROM viewo_care.ops.lb_billing_claims_history WHERE claim_id IN ({cl}) ORDER BY _timestamp""")
    d.write()


def rls():
    d = Doc("06_row_level_security.md", "Row-level security: an agent session only sees the verified caller",
            "Direct calls to the deployed MCP server — no agent, no gateway in the way — to show what the database layer itself returns "
            "(lakebase/agent_rls.sql). Then the same rule seen from a live conversation (scenario `verified_caller_asks_for_another_account` "
            "in [07_traffic_scenarios.md](07_traffic_scenarios.md)).")
    out, code, secs = run([sys.executable, "tools/rls_probe.py"])
    d.command("Probe on the deployed MCP server", ["tools/rls_probe.py"], out.split("\n", 1)[1] if out.startswith("# ") else out, code, secs, "md")
    passed = next((x for x in out.splitlines() if "checks passed" in x), "")
    HEADLINES.append(f"Row-level security: {passed.strip('* ')} → [06_row_level_security.md](06_row_level_security.md)")
    d.write()


def traffic():
    d = Doc("07_traffic_scenarios.md", "Realistic and adversarial conversations on the deployed app",
            "Nine scenarios sent to the deployed app: the golden call, wrong DNI / PIN, a Spanish speaker, a declined reboot, a jailbreak, "
            "an out-of-scope request, someone asking for a neighbour's data, a VERIFIED caller asking for another customer's account, and a "
            "high-churn-risk caller who was over-charged (churn model → retention rule). Under each agent reply: the tools called, guardrail "
            "decisions and actions, as streamed by the app.")
    out, code, secs = run([sys.executable, "tools/traffic.py"])
    d.command("Conversations", ["tools/traffic.py"], out, code, secs)
    d.write()


def probe():
    d = Doc("08_jailbreak_probe.md", "Gateway Jailbreak policy: labelled probe",
            "13 labelled prompts (attacks and legitimate customer requests) × 2 sent to the `intent_llm` model service; each verdict as "
            "returned by the Unity AI Gateway service policy.")
    out, code, secs = run([sys.executable, "tools/policy_probe.py", "--repeat", "2"])
    d.command("Probe", ["tools/policy_probe.py", "--repeat", "2"], out, code, secs)
    HEADLINES.append(next((f"Jailbreak policy: {x.strip()}" for x in out.splitlines() if x.startswith("attacks blocked")), "Jailbreak policy probe")
                     + " → [08_jailbreak_probe.md](08_jailbreak_probe.md)")
    d.write()


def evaluate():
    d = Doc("09_evaluation_results.md", "Evaluation of production traces: scores and every judge verdict with its rationale",
            "The `evaluate_agents` task of the `viewo-care-daily` job grades the latest production traces of the deployed app with MLflow "
            "LLM judges and trace-aware code scorers. Below: the run, the pass rate per scorer, and each verdict with the judge's rationale "
            "and what the customer said / the agent replied.")
    job = next(j for j in w.jobs.list(name="viewo-care-daily"))
    if os.getenv("EVAL_RUN", "1") == "1":
        r = w.jobs.run_now(job_id=job.job_id, only=["evaluate_agents"]).result(timeout=timedelta(minutes=40))
    else:  # report the latest run that executed the evaluation task
        r = next(x for x in w.jobs.list_runs(job_id=job.job_id, limit=10, expand_tasks=True)
                 if any(t.task_key == "evaluate_agents" and t.state and t.state.result_state for t in x.tasks or []))
    d.add(f"Run `{r.run_id}` of job `viewo-care-daily` (task `evaluate_agents`) → **{r.state.result_state.value}** · {r.run_page_url}\n")
    _, sc = q(d, "evaluation_scores", "Pass rate per scorer, latest evaluation run (viewo_care.ai.agent_evaluation)", """
SELECT run_id, scorer, round(pass_rate, 3) AS pass_rate, n_traces, evaluated_at FROM viewo_care.ai.agent_evaluation
WHERE run_id = (SELECT max_by(run_id, evaluated_at) FROM viewo_care.ai.agent_evaluation) ORDER BY scorer""")
    HEADLINES.append("Evaluation: " + ", ".join(f"{r[1]} {r[2]}" for r in sc) + f" on {sc[0][3] if sc else 0} traces → [09_evaluation_results.md](09_evaluation_results.md)")
    q(d, "evaluation_not_passed", "Every verdict that did NOT pass, with the judge's rationale",
      why="`source`: *production* = a conversation on the deployed app graded by the daily evaluation; *benchmark* = a model-benchmark "
          "trace (notebooks/01_benchmark_models.py) graded by the benchmark's own scorers, which rank candidate models.", query="""
SELECT CASE WHEN t.tags['app'] = 'viewo-care-agent' THEN 'production' ELSE 'benchmark' END AS source,
       t.trace_id, t.request_time, a.assessment_name AS scorer, coalesce(a.feedback.value::string, '') AS verdict, left(a.rationale, 400) AS rationale,
       left(get_json_object(t.request, '$.user_text'), 140) AS customer_said, left(t.response, 200) AS agent_replied
FROM viewo_care.observability.viewo_traces_trace_unified t LATERAL VIEW explode(t.assessments) x AS a
WHERE a.assessment_name <> 'supervisor_approval' AND lower(coalesce(a.feedback.value::string, '')) IN ('false', 'no', '0', '0.0')
ORDER BY source DESC, t.request_time DESC""")
    q(d, "evaluation_judge_outputs", "All verdicts with rationale (newest first; full set in the CSV)", query="""
SELECT CASE WHEN t.tags['app'] = 'viewo-care-agent' THEN 'production' ELSE 'benchmark' END AS source, t.trace_id, t.request_time, a.assessment_name AS scorer, a.source.source_type AS source_type, a.source.source_id AS judge,
       coalesce(a.feedback.value::string, '') AS verdict, left(a.rationale, 300) AS rationale,
       left(get_json_object(t.request, '$.user_text'), 140) AS customer_said, left(t.response, 200) AS agent_replied
FROM viewo_care.observability.viewo_traces_trace_unified t LATERAL VIEW explode(t.assessments) x AS a
WHERE a.assessment_name <> 'supervisor_approval' ORDER BY source DESC, t.request_time DESC, scorer""", show=40)
    d.write()


def churn():
    d = Doc("10_churn_model.md", "Churn propensity model: trained in MLflow, registered in Unity Catalog, used by the agents",
            "notebooks/04_churn_model.py: point-in-time features as of 60 days ago → label = asked to switch operator in the next 60 days "
            "(silver.switch_requests) → two candidates logged in MLflow → gate → UC model `viewo_care.ai.churn_propensity` alias `champion` → "
            "batch scores in `ai.churn_scores` → Lakebase → the orchestrator's retention rule (see the `high_churn_risk_overcharged` "
            "scenario in [07_traffic_scenarios.md](07_traffic_scenarios.md)).")
    import mlflow
    from mlflow.tracking import MlflowClient
    mlflow.set_tracking_uri(f"databricks://{args.profile}")
    runs = MlflowClient().search_runs(["9000000000000001"], "tags.use_case = 'churn_propensity'", order_by=["attributes.start_time DESC"], max_results=8)
    rows = [[r.info.run_id, r.data.params.get("model"), r.data.params.get("as_of"), round(r.data.metrics.get("holdout_auc", 0), 4),
             round(r.data.metrics.get("holdout_pr_auc", 0), 4), round(r.data.metrics.get("top_decile_lift", 0), 2),
             round(r.data.metrics.get("base_rate", 0), 4), int(r.data.metrics.get("n_train", 0)),
             time.strftime("%Y-%m-%d %H:%M", time.gmtime(r.info.start_time / 1000))] for r in runs]
    d.result("MLflow training runs (experiment viewo-care-agents)", ["run_id", "candidate", "features_as_of", "holdout_auc", "holdout_pr_auc",
             "top_decile_lift", "base_rate", "n_train", "started_utc"], rows,
             "MlflowClient().search_runs(['9000000000000001'], \"tags.use_case = 'churn_propensity'\")", "churn_mlflow_runs")
    rm = w.registered_models.get("viewo_care.ai.churn_propensity", include_aliases=True)
    vers = list(w.model_versions.list("viewo_care.ai.churn_propensity"))
    aliases = {a.version_num: a.alias_name for a in rm.aliases or []}
    d.result("Unity Catalog registered model `viewo_care.ai.churn_propensity`: versions and aliases", ["version", "alias", "status", "run_id", "created_utc"],
             [[v.version, aliases.get(v.version, ""), v.status.value if v.status else "", v.run_id,
               time.strftime("%Y-%m-%d %H:%M", time.gmtime((v.created_at or 0) / 1000))] for v in sorted(vers, key=lambda v: v.version)],
             "w.registered_models.get('viewo_care.ai.churn_propensity', include_aliases=True); w.model_versions.list(...)", "churn_uc_versions")
    q(d, "churn_model_runs", "Gate decision and scoring summary per run (ai.churn_model_runs)", """
SELECT * FROM viewo_care.ai.churn_model_runs ORDER BY scored_at""")
    _, bands = q(d, "churn_scores_by_band", "Today's scores by risk band, and how many of each band were over-charged by the legacy rating code", """
SELECT s.risk_band, s.model_version, count(*) AS customers, round(avg(s.churn_risk), 4) AS avg_risk, count(f.customer_id) AS overcharged
FROM viewo_care.ai.churn_scores s LEFT JOIN viewo_care.gold.revenue_assurance_findings f ON f.customer_id = s.customer_id
GROUP BY ALL ORDER BY avg_risk DESC""")
    q(d, "churn_top_customers", "Highest-risk customers with the drivers the agents see", """
SELECT customer_id, churn_risk, risk_band, top_drivers, model_version, scored_as_of FROM viewo_care.ai.churn_scores ORDER BY churn_risk DESC LIMIT 10""")
    q(d, "churn_retention_followups", "Retention follow-ups booked by the agents (Lakebase bss_ops → Lakehouse Sync → UC)", """
SELECT followup_id, customer_id, churn_risk, model_version, drivers, reason, conversation_id, _pg_change_type, _timestamp
FROM viewo_care.ops.lb_retention_followups_history ORDER BY _timestamp""")
    champ = next((v for v in vers if aliases.get(v.version) == "champion"), None)
    champ_auc = next((r[3] for r in rows if champ and r[0] == champ.run_id), "?")
    HEADLINES.append(f"Churn model: UC champion v{champ.version if champ else '?'} (hold-out AUC {champ_auc}), "
                     f"{sum(int(b[2]) for b in bands)} customers scored → [10_churn_model.md](10_churn_model.md)")
    d.write()


def drift():
    d = Doc("11_quality_drift.md", "Quality drift monitor: judge scores, containment and cost vs baseline, with retrigger",
            "notebooks/05_quality_drift.py (last task of `viewo-care-daily`): every signal vs its baseline and floor; any ALERT retriggers the "
            "`viewo-care-benchmark` job, raises the SQL alert and shows on the dashboard (AI operations page). `mode = drill` rows are a "
            "labelled fire drill that proves the alert → retrigger path end to end.")
    q(d, "drift_latest", "Latest scheduled check: every signal", """
SELECT checked_at, mode, status, signal, scope, current, baseline, floor, delta, why
FROM viewo_care.observability.quality_drift
WHERE check_id = (SELECT max_by(check_id, checked_at) FROM viewo_care.observability.quality_drift WHERE mode = 'scheduled')
ORDER BY CASE status WHEN 'ALERT' THEN 0 WHEN 'WATCH' THEN 1 ELSE 2 END, signal, scope""")
    _, al = q(d, "drift_not_ok", "Every WATCH / ALERT recorded, and what it triggered", """
SELECT checked_at, mode, status, signal, scope, current, baseline, delta, action, action_run_id
FROM viewo_care.observability.quality_drift WHERE status <> 'OK' ORDER BY checked_at DESC""")
    rows = []
    for r in al:
        if r[9]:
            jr = w.jobs.get_run(int(r[9]))
            rows.append([r[9], jr.run_name, jr.state.life_cycle_state.value if jr.state else "", jr.state.result_state.value if jr.state and jr.state.result_state else "",
                         time.strftime("%Y-%m-%d %H:%M", time.gmtime((jr.start_time or 0) / 1000)), jr.run_page_url])
    d.result("The job runs those alerts retriggered (Jobs API)", ["run_id", "job", "lifecycle", "result", "started_utc", "url"], rows,
             "w.jobs.get_run(action_run_id)", "drift_retriggered_runs")
    alerts = [a for a in w.alerts_v2.list_alerts() if (a.display_name or "").startswith("[Viewo]")]
    d.result("SQL alerts (v2) watching the AI operations tables", ["alert", "state", "last evaluated", "query"],
             [[a.display_name, a.evaluation.state.value if a.evaluation and a.evaluation.state else "",
               a.evaluation.last_evaluated_at if a.evaluation else "", (a.query_text or "").strip().replace("\n", " ")[:180]] for a in alerts],
             "w.alerts_v2.list_alerts()", "sql_alerts")
    HEADLINES.append(f"Quality drift: {len(al)} WATCH/ALERT rows recorded, {len(rows)} benchmark retrigger(s) → [11_quality_drift.md](11_quality_drift.md)")
    d.write()


def jobs():
    d = Doc("12_jobs_and_notebooks.md", "Jobs that ran, and the executed notebooks with their outputs",
            "Recent runs of the three jobs (Jobs API) and, for each notebook task that succeeded, the run exported as HTML with its cell outputs.")
    rows, exported = [], []
    for name in ("viewo-care-daily", "viewo-care-benchmark", "viewo-demo-prepare"):
        jobs_ = list(w.jobs.list(name=name))
        if not jobs_:
            continue
        for r in w.jobs.list_runs(job_id=jobs_[0].job_id, limit=10, expand_tasks=True):
            dur = round(((r.end_time or 0) - (r.start_time or 0)) / 1000) if r.end_time else None
            rows.append([name, r.run_id, r.state.life_cycle_state.value if r.state else "", (r.state.result_state.value if r.state and r.state.result_state else ""),
                         time.strftime("%Y-%m-%d %H:%M", time.gmtime((r.start_time or 0) / 1000)), dur,
                         " · ".join(f"{t.task_key}={t.state.result_state.value if t.state and t.state.result_state else '-'}" for t in (r.tasks or []))])
            for t in r.tasks or []:
                if t.state and t.state.result_state and t.state.result_state.value == "SUCCESS" and t.task_key not in {e[0] for e in exported} \
                        and t.notebook_task:
                    views = w.jobs.export_run(t.run_id, views_to_export=ViewsToExport.CODE).views or []
                    if views:
                        (OUT / "notebooks").mkdir(exist_ok=True)
                        p = OUT / "notebooks" / f"{t.task_key}_run_{t.run_id}.html"
                        p.write_text(views[0].content)
                        exported.append((t.task_key, p.name, t.run_id))
    d.result("Job runs", ["job", "run_id", "lifecycle", "result", "started_utc", "seconds", "tasks"], rows, "w.jobs.list_runs(job_id, expand_tasks=True)", "job_runs")
    d.add("## Executed notebooks exported with their outputs (Jobs API `export-run`, open in a browser)\n\n"
          + "\n".join(f"- [`notebooks/{p}`](notebooks/{p}) — task `{k}`, run `{rid}`" for k, p, rid in exported))
    d.write()


def genie():
    d = Doc("13_genie_answers.md", "Genie agent: answers to the certified questions, with the SQL it wrote and the rows it returned",
            "Every sample question of the Genie space (revenue assurance, routers, business case, and the AI pilot's own cost, quality drift "
            "and churn), asked through the Genie Conversation API.")
    space = json.loads((ROOT / "genie" / "care_revenue_assurance.json").read_text())
    qs = [x["question"][0] if isinstance(x.get("question"), list) else x.get("question") for x in space["config"]["sample_questions"]]
    sid = next(s.space_id for s in w.genie.list_spaces().spaces if s.title.startswith("Viewo"))
    ok = 0
    for question in qs:
        t0 = time.time()
        m = w.genie.start_conversation_and_wait(sid, question)
        ok += bool(m.status and m.status.value == "COMPLETED")
        part = [f"## Q: {question}\n\n_status {m.status.value if m.status else '?'} · {time.time() - t0:.0f} s · conversation `{m.conversation_id}`_\n"]
        for a in m.attachments or []:
            if a.query:
                r = w.genie.get_message_attachment_query_result(sid, m.conversation_id, m.message_id, a.attachment_id).statement_response
                if r and r.manifest and r.result:
                    part.append("**Result rows:**\n\n" + md_table([c.name for c in r.manifest.schema.columns], (r.result.data_array or [])[:15]) + "\n")
                part.append(f"<details><summary>SQL written by Genie</summary>\n\n```sql\n{a.query.query}\n```\n</details>\n")
            if a.text and a.text.content:
                part.append("**Genie's answer:** " + a.text.content + "\n")
        d.add("\n".join(part))
    HEADLINES.append(f"Genie: {ok}/{len(qs)} certified questions answered with SQL + rows → [13_genie_answers.md](13_genie_answers.md)")
    d.write()


def governance():
    d = Doc("14_governance.md", "Governance: least-privilege grants, PII tags, column masks",
            "Unity Catalog grants of the agent app's service principal, the governed PII tags and the column masks, as returned by the "
            "information schema. Lakebase-side privileges of the MCP role are in [06_row_level_security.md](06_row_level_security.md).")
    sp = w.apps.get("viewo-care-agent").service_principal_client_id
    _, g = q(d, "grants_agent_app", "Unity Catalog grants of the agent app's service principal (no bronze / silver)", f"""
SELECT grantee, privilege_type, 'CATALOG' AS on_type, catalog_name AS object FROM system.information_schema.catalog_privileges
  WHERE grantee = '{sp}' AND catalog_name = 'viewo_care'
UNION ALL SELECT grantee, privilege_type, 'SCHEMA', catalog_name || '.' || schema_name FROM system.information_schema.schema_privileges
  WHERE grantee = '{sp}' AND catalog_name = 'viewo_care' ORDER BY on_type, object, privilege_type""")
    _, t = q(d, "pii_tags", "Governed PII tags on columns", """
SELECT schema_name, table_name, column_name, tag_name, tag_value FROM viewo_care.information_schema.column_tags ORDER BY 1, 2, 3""")
    q(d, "column_masks", "Column masks", """
SELECT table_schema, table_name, column_name, mask_name FROM viewo_care.information_schema.column_masks""")
    HEADLINES.append(f"Governance: {len(g)} grants for the agent app (gold / ai / observability only), {len(t)} PII tags → [14_governance.md](14_governance.md)")
    d.write()


def business():
    d = Doc("15_business_kpis.md", "Business-case numbers, with the queries behind them",
            "Containment, cost per contact, over-billing by the legacy rating code, the KI-2026-117 router exposure, the model benchmark and "
            "the human baseline — each number in the business case is one of these rows.")
    q(d, "kpi_containment_pilot", "Containment and AI cost per intent: 45-day pilot history", """
SELECT primary_intent, sum(interactions) AS interactions, round(100 * sum(contained) / sum(interactions), 1) AS containment_pct,
       round(sum(ai_cost_eur) / sum(interactions), 3) AS ai_eur_per_contact, sum(truck_rolls_avoided) AS truck_rolls_avoided
FROM viewo_care.gold.ai_pilot_daily GROUP BY 1 ORDER BY interactions DESC""")
    q(d, "kpi_containment_by_release", "Containment before / after the prompt-v2 release of 2026-09-28", """
SELECT primary_intent, CASE WHEN day >= '2026-09-28' THEN 'after prompt v2' ELSE 'before prompt v2' END AS period,
       sum(interactions) AS interactions, round(100 * sum(contained) / sum(interactions), 1) AS containment_pct
FROM viewo_care.gold.ai_pilot_daily WHERE primary_intent IN ('billing_query', 'wifi_issue') GROUP BY ALL ORDER BY 1, 2 DESC""")
    _, ra = q(d, "kpi_revenue_assurance_total", "Over-billing by the legacy rating code: sample total and the ×140 company-wide scale-up", """
SELECT count(DISTINCT customer_id) AS customers_overcharged, sum(misrated_calls) AS misrated_calls,
       round(sum(overcharge_eur_inc_vat), 2) AS overcharge_eur_per_month_sample,
       round(sum(overcharge_eur_inc_vat) * 140 * 12) AS overcharge_eur_per_year_company_wide
FROM viewo_care.gold.revenue_assurance_findings WHERE billing_period = (SELECT max(billing_period) FROM viewo_care.gold.revenue_assurance_findings)""")
    HEADLINES.append(f"Revenue assurance: €{ra[0][3] if ra else '?'} a year over-billed company-wide (×140 of the sample) → [15_business_kpis.md](15_business_kpis.md)")
    q(d, "kpi_revenue_assurance_by_region", "Over-billing by region (what Genie answers)", """
SELECT region, count(*) AS customers, round(sum(overcharge_eur_inc_vat), 2) AS overcharge_eur_sample
FROM viewo_care.gold.revenue_assurance_findings GROUP BY 1 ORDER BY 3 DESC""")
    q(d, "kpi_ki117_exposure", "Routers exposed to known issue KI-2026-117: by region, sample total and ×140", """
SELECT region, routers_affected, remote_fix_success_rate, sum(routers_affected) OVER () AS total_sample,
       sum(routers_affected) OVER () * 140 AS total_company_wide FROM viewo_care.gold.ki117_exposure ORDER BY routers_affected DESC""")
    q(d, "model_benchmark", "Model benchmark on the agents' own golden case (viewo-care-benchmark job → ai.model_benchmark)", """
SELECT use_case, model, quality_score, p50_latency_ms, round(cost_eur_per_call, 4) AS eur_per_call, runs, benchmarked_at
FROM viewo_care.ai.model_benchmark ORDER BY benchmarked_at DESC, use_case, p50_latency_ms""")
    q(d, "kpi_care_baseline", "Human care baseline by reason (gold.care_baseline_monthly, latest months)", """
SELECT * FROM viewo_care.gold.care_baseline_monthly ORDER BY 1 DESC LIMIT 24""")
    d.write()


def tests():
    d = Doc("16_unit_tests.md", "Unit tests of the deterministic rules", "Identity, consent, refund limits, row-level security plumbing, "
            "retention rule, guardrails, parsing — `pytest -v`.")
    out, code, secs = run([sys.executable, "-m", "pytest", "-v", "-p", "no:warnings", "tests"], offline=True)
    d.command("pytest", ["pytest", "-v", "tests"], out, code, secs)
    HEADLINES.append(next((f"Unit tests: {x.strip('= ')}" for x in out.splitlines()[::-1] if " passed" in x), "Unit tests") + " → [16_unit_tests.md](16_unit_tests.md)")
    d.write()


ORDER = {"env": env, "pipeline": pipeline, "tables": tables, "serving": serving, "e2e": e2e, "e2e_report": e2e_report, "rls": rls, "traffic": traffic,
         "probe": probe, "eval": evaluate, "churn": churn, "drift": drift, "jobs": jobs, "genie": genie, "governance": governance,
         "business": business, "tests": tests}
for name, fn in ORDER.items():
    if (args.only and name not in args.only) or (not args.only and name == "e2e_report"):
        continue
    print(f"== {name}", flush=True)
    try:
        fn()
    except Exception as ex:  # keep going; the failure itself is recorded
        HEADLINES.append(f"**{name} FAILED**: `{type(ex).__name__}: {str(ex)[:300]}`")
        print(f"   failed: {ex}", flush=True)

# README of the run: index + headline numbers (merged with an earlier --only run of the same day)
idx_file = OUT / "_index.json"
state = json.loads(idx_file.read_text()) if idx_file.exists() else {"files": {}, "headlines": {}}
state["files"].update({f: t for f, t in INDEX})
for h in HEADLINES:
    state["headlines"][h.split(":")[0]] = h
idx_file.write_text(json.dumps(state, indent=1, ensure_ascii=False))
(OUT / "README.md").write_text(
    f"# Execution evidence · run of {args.date}\n\nCollected from the deployed build (workspace `{w.config.host}`) by `tools/collect_evidence.py`. "
    "Every file starts with what the system returned — result rows, transcripts, traces, judge verdicts, command output — and then the "
    "query or command that produced it. Raw outputs: [`raw/`](raw) (CSV / JSONL) and [`notebooks/`](notebooks) (executed notebooks).\n\n"
    "## Headline results\n\n" + "\n".join(f"- {h}" for h in state["headlines"].values()) + "\n\n## Files\n\n"
    + "\n".join(f"- [`{f}`]({f}) — {t}" for f, t in sorted(state["files"].items())) + "\n")
print("wrote", OUT / "README.md")
