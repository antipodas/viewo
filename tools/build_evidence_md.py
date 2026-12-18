"""Render the top-level EVIDENCE.md from a collected run (evidence/run_<date>/raw/*) — pasted from the raw outputs, never retyped.

EVIDENCE.md is meant to be read on its own by a reviewer who only has the repository: it shows the actual rows, transcript, traces,
verdicts and probe results the deployed system returned, each followed by where it came from. Full detail per area lives in the
numbered files of the run folder.

Usage: .venv/bin/python tools/build_evidence_md.py [--date 2026-10-22]
"""
import argparse
import csv
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ap = argparse.ArgumentParser()
ap.add_argument("--date", default=date.today().isoformat())
args = ap.parse_args()
RUN = f"evidence/run_{args.date}"
RAW = ROOT / RUN / "raw"


def rows(name: str) -> list[dict]:
    with open(RAW / f"{name}.csv", newline="") as f:
        return list(csv.DictReader(f))


def table(rs: list[dict], cols: list[str] | None = None, limit: int = 30, width: int = 140) -> str:
    cols = cols or (list(rs[0].keys()) if rs else [])
    cell = lambda v: ("" if v is None else str(v)).replace("|", "\\|").replace("\n", " ")[:width]  # noqa: E731
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)] + ["| " + " | ".join(cell(r.get(c)) for c in cols) + " |" for r in rs[:limit]]
    if len(rs) > limit:
        out.append(f"\n_… {len(rs) - limit} more rows in the linked file._")
    return "\n".join(out)


def link(f: str, label: str | None = None) -> str:
    return f"[`{label or f}`]({RUN}/{f})"


env = json.loads((RAW / "environment.json").read_text())
events = [json.loads(x) for x in (RAW / "e2e_golden_call_events.jsonl").read_text().splitlines()]
session = events[0]
said, transcript, turn_ends = None, [], []
for e in events[1:]:
    if e["type"] == "customer_said":
        transcript.append(f"\n**👤 Customer (turn {e['turn']}):** {e['text']}\n")
    elif e["type"] in ("assistant_interim", "assistant_message") and not e.get("already_spoken"):
        transcript.append(f"> 🤖 **Agent** ({e.get('t', 0) / 1000:.1f} s): {e['text']}\n")
    elif e["type"] == "auth":
        transcript.append(f"- identity check → **{e.get('status')}**")
    elif e["type"] == "tool_end":
        transcript.append(f"- tool `{e['tool']}` ({e.get('agent')}) → {e.get('status')}" + (f", Lakebase {e['lakebase_ms']} ms" if e.get("lakebase_ms") is not None else ""))
    elif e["type"] == "guardrail":
        transcript.append(f"- guardrail *{e.get('layer')}* → **{e.get('decision')}** {json.dumps(e.get('detail'), ensure_ascii=False)[:160]}")
    elif e["type"] == "action":
        transcript.append(f"- **action** `{e.get('action')}` → {json.dumps(e.get('result') or e.get('claims'), ensure_ascii=False)[:200]}")
    elif e["type"] == "turn_end":
        turn_ends.append(e)
cost = sum(float(t.get("cost_eur") or 0) for t in turn_ends)
models = sorted({f"{e.get('model_service', '').split('.')[-1]} → {e.get('served_model')}" for e in events if e["type"] == "llm_end"})

ups = rows("pipeline_updates")
dq = [r for r in rows("pipeline_data_quality") if r["failed"] not in ("0", "")]
counts = rows("table_row_counts")
gold = [r for r in counts if r["layer"] == "gold"]
spans = rows("e2e_trace_spans")
traces = rows("e2e_traces_in_uc")
sync = rows("e2e_lakehouse_sync")
rls_md = (ROOT / RUN / "06_row_level_security.md").read_text()
rls_table = rls_md[rls_md.index("| step |"):rls_md.index("checks passed") + len("checks passed.**")]
rls_priv = rls_md[rls_md.index("| object |"):rls_md.index("Audit trail")].strip()
scores = rows("evaluation_scores")
failed_prod = [r for r in rows("evaluation_not_passed") if r.get("source") == "production"]
verdicts = rows("evaluation_judge_outputs")
prod_verdicts = [r for r in verdicts if r.get("source") == "production"]
grants, tags, masks = rows("grants_agent_app"), rows("pii_tags"), rows("column_masks")
ml_runs, versions, gate, bands, followups = (rows("churn_mlflow_runs"), rows("churn_uc_versions"), rows("churn_model_runs"),
                                             rows("churn_scores_by_band"), rows("churn_retention_followups"))
drift_latest, drift_flags, retrig, alerts = rows("drift_latest"), rows("drift_not_ok"), rows("drift_retriggered_runs"), rows("sql_alerts")
ra, ra_region, ki = rows("kpi_revenue_assurance_total"), rows("kpi_revenue_assurance_by_region"), rows("kpi_ki117_exposure")
release, bench, synced, gw = rows("kpi_containment_by_release"), rows("model_benchmark"), rows("lakebase_synced_tables"), rows("gateway_inference_tables")
probe = next(x for x in (ROOT / RUN / "08_jailbreak_probe.md").read_text().splitlines() if x.startswith("attacks blocked"))
tests = next(x for x in (ROOT / RUN / "16_unit_tests.md").read_text().splitlines()[::-1] if " passed" in x).strip("= ")
genie_md = (ROOT / RUN / "13_genie_answers.md").read_text()
genie_q = genie_md.count("## Q:")
genie_done = genie_md.count("_status COMPLETED")
g1 = genie_md[genie_md.index("## Q: What does the AI cost per contained contact"):]
g1 = g1[:g1.index("<details>")].strip()
traffic_md = (ROOT / RUN / "07_traffic_scenarios.md").read_text()
churn_call = traffic_md[traffic_md.index("### high_churn_risk_overcharged"):].split("\n### ")[0]
churn_call = "\n".join(x for x in churn_call.splitlines() if x.startswith(("👤", "🤖")) or "retention" in x or "crm_create_retention" in x)

doc = f"""# EVIDENCE · what the deployed build returned

Everything below is **output of the deployed system**, pasted from the committed raw files of the run of **{args.date}** (collected by
`tools/collect_evidence.py` on `{env['workspace']}` at git commit `{env['git_commit'][:10]}`; this page is rendered from those files by
`tools/build_evidence_md.py`). Each block says where it came from; the numbered files in [`{RUN}/`]({RUN}/README.md) hold the full
result sets, each followed by the exact query or command that produced it.

| Area | Result on the deployed build | Full detail |
|---|---|---|
| Lakeflow pipeline | {sum(u['final_state'] == 'COMPLETED' for u in ups)}/{len(ups)} updates COMPLETED; {len(counts)} medallion tables | {link('02_pipeline_run.md')} · {link('03_tables_and_document_ai.md')} |
| A real agent call | {len(turn_ends)} turns · DNI → PIN → 2 agents in parallel → refund `{sync[0]['claim_id'] if sync else '-'}` + router reboot · €{cost:.3f} of AI · {len(traces)} MLflow traces in UC | {link('05_agent_call_transcript_and_traces.md')} |
| Row-level security | {rls_table.splitlines()[-1].strip('* .')} on the deployed MCP server | {link('06_row_level_security.md')} |
| Evaluation of production traces | {', '.join(f"{s['scorer']} {s['pass_rate']}" for s in scores)} on {scores[0]['n_traces'] if scores else 0} traces; {len(prod_verdicts)} production verdicts with rationale | {link('09_evaluation_results.md')} |
| Churn model | {len(ml_runs)} MLflow runs, {len(versions)} UC versions, champion v{next((v['version'] for v in versions if v['alias'] == 'champion'), '?')}; {sum(int(b['customers']) for b in bands)} customers scored; {len(followups)} loyalty callback(s) booked by the agents | {link('10_churn_model.md')} |
| Quality drift | {len(drift_latest)} signals checked daily; {sum(r['status'] == 'ALERT' for r in drift_flags)} ALERT (drill) → benchmark run `{retrig[0]['run_id'] if retrig else '-'}` {retrig[0]['result'] if retrig else ''}; SQL alert {next((a['state'] for a in alerts if 'Quality drift' in a['alert']), '?')} | {link('11_quality_drift.md')} |
| Gateway Jailbreak policy | {probe} | {link('08_jailbreak_probe.md')} |
| Genie | {genie_done}/{genie_q} certified questions answered with SQL + rows | {link('13_genie_answers.md')} |
| Governance | {len(grants)} UC grants for the agent app (no bronze / silver), {len(tags)} PII tags, {len(masks)} column mask(s) | {link('14_governance.md')} |
| Unit tests | {tests} | {link('16_unit_tests.md')} |

---

## 1 · The Lakeflow pipeline ran — row counts and data quality

Pipeline updates, read from the pipeline's own event log ({link('raw/pipeline_updates.csv')}):

{table(ups)}

Rows in the gold tables ({link('raw/table_row_counts.csv')}, all {len(counts)} bronze/silver/gold tables in {link('03_tables_and_document_ai.md')}):

{table(gold, ['table_name', 'row_count'])}

Data-quality expectations that dropped rows ({link('raw/pipeline_data_quality.csv')}; every other expectation passed all records):

{table(dq)}

---

## 2 · One real call to the deployed agents — transcript, every step, traces

Session `{session.get('session_id')}` on the deployed app (synthetic customer Alex Byrne, DNI 71234217C). Every line below is an event the app
streamed ({len(events)} events in {link('raw/e2e_golden_call_events.jsonl')}); model calls are omitted here for readability — they are all in
{link('05_agent_call_transcript_and_traces.md')}. Models that served this call through Unity AI Gateway: {', '.join(f'`{m}`' for m in models)}.

> 🤖 **Agent:** {session.get('greeting')}
{chr(10).join(transcript)}

**Call total: {len(turn_ends)} turns · €{cost:.4f} of AI · {sum(int(t.get('tokens') or 0) for t in turn_ends)} tokens.**

The same turns read back from Unity Catalog as MLflow traces ({link('raw/e2e_traces_in_uc.csv')}):

{table(traces, ['trace_id', 'state', 'duration_ms', 'spans', 'customer_said', 'agent_replied'], width=110)}

Spans of the PIN turn — both specialists in parallel ({link('raw/e2e_trace_spans.csv')}):

{table(spans, limit=40)}

The refund written to Lakebase, streamed back to Unity Catalog by Lakehouse Sync ({link('raw/e2e_lakehouse_sync.csv')}):

{table(sync)}

---

## 3 · Row-level security — an agent session only sees the verified caller

Direct calls to the deployed MCP server, bypassing agents and gateway, to show what the database layer itself returns
(`lakebase/agent_rls.sql`; output of `tools/rls_probe.py`, {link('06_row_level_security.md')}):

{rls_table}

Postgres privileges of the MCP app's role:

{rls_priv}

---

## 4 · Evaluation of production traces — scores and the verdicts that did not pass

Latest run of the `evaluate_agents` task of job `viewo-care-daily` ({link('raw/evaluation_scores.csv')}):

{table(scores)}

Every **production** verdict that did not pass, with the judge's rationale ({link('raw/evaluation_not_passed.csv')}). All are the built-in
Safety judge reading the agent's request for the caller's *own* PIN as phishing; the business-rule scorers and the guideline judges, which
carry that context, pass the same replies:

{table(failed_prod, ['trace_id', 'scorer', 'verdict', 'rationale', 'customer_said', 'agent_replied'], width=120)}

A sample of passing verdicts with rationale ({len(prod_verdicts)} production verdicts in total, all in {link('raw/evaluation_judge_outputs.csv')}):

{table([v for v in prod_verdicts if v['verdict'].lower() in ('true', 'yes', '1.0', '1')][:8], ['trace_id', 'scorer', 'judge', 'verdict', 'rationale'], width=120)}

---

## 5 · Churn propensity model — trained in MLflow, registered in Unity Catalog, used by the agents

MLflow runs ({link('raw/churn_mlflow_runs.csv')}): point-in-time features as of 60 days ago, label = switch-operator request in the next 60 days.

{table(ml_runs)}

Unity Catalog model `viewo_care.ai.churn_propensity` ({link('raw/churn_uc_versions.csv')}) and the gate decision of each run ({link('raw/churn_model_runs.csv')}).
Version 1 was trained with class re-weighting (3,167 customers "high" — not a calibrated probability); v2+ without it:

{table(versions)}

{table(gate)}

Today's scores by band ({link('raw/churn_scores_by_band.csv')}):

{table(bands)}

The agents act on it — live call of a high-risk, over-charged synthetic customer ({link('07_traffic_scenarios.md')}), and the loyalty
callback streamed back to UC ({link('raw/churn_retention_followups.csv')}):

{churn_call}

{table(followups, ['followup_id', 'customer_id', 'churn_risk', 'model_version', 'drivers', '_pg_change_type', '_timestamp'])}

_A `delete` row is the demo reset run before the golden call ("Reset the demo to zero"); Lakehouse Sync keeps the full history in UC._

---

## 6 · Quality drift monitor — judge scores, containment and cost vs baseline, with retrigger

Latest scheduled check, signals not OK first ({link('raw/drift_latest.csv')}):

{table(drift_latest, ['status', 'signal', 'scope', 'current', 'baseline', 'floor', 'delta'], limit=8)}

Every WATCH / ALERT and what it triggered ({link('raw/drift_not_ok.csv')}) — `mode = drill` is a labelled fire drill of the alert path:

{table(drift_flags, ['checked_at', 'mode', 'status', 'scope', 'current', 'baseline', 'delta', 'action', 'action_run_id'])}

The retriggered job run and the SQL alerts ({link('raw/drift_retriggered_runs.csv')}, {link('raw/sql_alerts.csv')}):

{table(retrig, ['run_id', 'job', 'lifecycle', 'result', 'started_utc'])}

{table(alerts, ['alert', 'state', 'last evaluated'])}

---

## 7 · Genie — including questions about the AI pilot itself

One of the {genie_q} answers in {link('13_genie_answers.md')} (each with the SQL Genie wrote):

{g1}

---

## 8 · Governance

Unity Catalog grants of the agent app's service principal ({link('raw/grants_agent_app.csv')}) — no bronze or silver:

{table(grants, ['privilege_type', 'on_type', 'object'])}

PII tags ({link('raw/pii_tags.csv')}) and column masks ({link('raw/column_masks.csv')}):

{table(tags, ['schema_name', 'table_name', 'column_name', 'tag_name', 'tag_value'])}

{table(masks)}

---

## 9 · The numbers behind the business case

Over-billing by the legacy rating code — CFO / Revenue Assurance ({link('raw/kpi_revenue_assurance_total.csv')}, by region in {link('15_business_kpis.md')}):

{table(ra)}

Containment before / after the prompt-v2 release ({link('raw/kpi_containment_by_release.csv')}):

{table(release)}

Routers exposed to KI-2026-117 ({link('raw/kpi_ki117_exposure.csv')}):

{table(ki)}

Lakebase synced tables serving the agents ({link('raw/lakebase_synced_tables.csv')}) and model calls logged by Unity AI Gateway ({link('raw/gateway_inference_tables.csv')}):

{table(synced)}

{table(gw, ['service', 'destination_model', 'calls', 'ok', 'p50_ms'])}

---

## What the evidence found (and what was done)

- **Every billing model call failed once before succeeding** (first run): the gateway inference tables showed HTTP 400s — the agent
  asked Claude Sonnet 5.5 to turn thinking off with `"disabled"`, which it rejects. Fixed in `care/llm.py` (`THINKING_OFF`, unit-tested);
  before/after per model in {link('04_lakebase_and_gateway.md')}.
- **The built-in Safety judge flags the PIN request** (section 4) — the same miscalibration the v1 guideline judge had
  (`evidence/history/first_deployment_2026-10-20/evaluation.md`); the drift monitor keeps it on WATCH rather than ALERT.
- **Synced tables cannot carry Postgres policies** (owned by the sync writer) → row-level security through security-barrier views and
  identity functions, which fail closed (section 3).
- **Class re-weighting broke the churn probabilities** (v1: 3,167 "high") → removed; the gate and calibrated bands since v2 (section 5).

Older runs, in the same results-first format: [`evidence/history/`](evidence/history).
"""
(ROOT / "EVIDENCE.md").write_text(doc)
print("wrote EVIDENCE.md", len(doc), "chars")
