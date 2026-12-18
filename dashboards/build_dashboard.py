"""Build the 'Viewo · Agentic Care Outcomes' AI/BI dashboard (3 pages: Business outcomes / AI operations / AI cost).

Usage: python dashboards/build_dashboard.py   → writes dashboards/viewo_agentic_care.lvdash.json (deployed by the bundle)
Dataset queries use schema.table names; the catalog comes from dataset_catalog in resources/08_dashboard.yml.
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).parent
AGENT_COLORS = [{"value": "Orchestrator", "color": "#3987e5"}, {"value": "Billing Agent", "color": "#d95926"},
                {"value": "Tech Support Agent", "color": "#199e70"}]
EUR = {"type": "number-currency", "currencyCode": "EUR", "abbreviation": "compact", "decimalPlaces": {"type": "max", "places": 2}}
EUR4 = {"type": "number-currency", "currencyCode": "EUR", "decimalPlaces": {"type": "max", "places": 4}}
PCT = {"type": "number-percent", "decimalPlaces": {"type": "max", "places": 1}}
NUM = {"type": "number", "abbreviation": "compact", "decimalPlaces": {"type": "max", "places": 1}}
DEC2 = {"type": "number-plain", "decimalPlaces": {"type": "max", "places": 2}}
MS = {"type": "number-plain", "decimalPlaces": {"type": "max", "places": 0}, "suffix": " ms"}

_rel = HERE.parent / "out" / "landing" / "ai_ops" / "releases" / "release_events.csv"
RELEASES = [(r["release_date"], f"{r['asset']} {r['version']}") for r in csv.DictReader(_rel.open())] if _rel.exists() else []
AGENT_LABEL = ("CASE WHEN agent = 'orchestrator' THEN 'Orchestrator' WHEN agent = 'billing_agent' THEN 'Billing Agent' "
               "WHEN agent = 'tech_support_agent' THEN 'Tech Support Agent' ELSE agent END AS agent_label")


def ql(sql: str) -> list[str]:
    return [line + "\n" for line in sql.strip().splitlines()]


datasets = [
    {"name": "ds_kpis", "displayName": "AI care KPIs (pilot + live)", "queryLines": ql("""
SELECT day AS event_date, channel, primary_intent, source, interactions, contained, multi_intent, ai_cost_eur, human_cost_avoided_eur,
       refunded_eur, truck_rolls_avoided, coalesce(csat, 0) * interactions AS csat_x_n, CASE WHEN csat IS NULL THEN 0 ELSE interactions END AS csat_n
FROM observability.ai_kpis_daily"""),
     "columns": [
         {"displayName": "Interactions", "expression": "SUM(`interactions`)"},
         {"displayName": "Containment", "expression": "SUM(`contained`) / SUM(`interactions`)"},
         {"displayName": "AI cost", "expression": "SUM(`ai_cost_eur`)"},
         {"displayName": "AI cost per interaction", "expression": "SUM(`ai_cost_eur`) / SUM(`interactions`)"},
         {"displayName": "Human cost avoided", "expression": "SUM(`human_cost_avoided_eur`)"},
         {"displayName": "Truck rolls avoided", "expression": "SUM(`truck_rolls_avoided`)"},
         {"displayName": "Net benefit", "expression": "SUM(`human_cost_avoided_eur`) + 95 * SUM(`truck_rolls_avoided`) - SUM(`ai_cost_eur`)"},
         {"displayName": "Refunds to customers", "expression": "SUM(`refunded_eur`)"},
         {"displayName": "Multi-intent share", "expression": "SUM(`multi_intent`) / SUM(`interactions`)"},
         {"displayName": "CSAT", "expression": "SUM(`csat_x_n`) / SUM(`csat_n`)"},
     ]},
    {"name": "ds_steps", "displayName": "AI agent steps (pilot + live)", "queryLines": ql(f"""
SELECT day AS event_date, {AGENT_LABEL}, model, source, calls, failed_calls, input_tokens, output_tokens, cost_eur, retry_cost_eur,
       p50_latency_ms * calls AS p50_x_calls, p95_latency_ms
FROM observability.ai_steps_daily"""),
     "columns": [
         {"displayName": "LLM calls", "expression": "SUM(`calls`)"},
         {"displayName": "Failure rate", "expression": "SUM(`failed_calls`) / SUM(`calls`)"},
         {"displayName": "Step cost", "expression": "SUM(`cost_eur`)"},
         {"displayName": "Retry overspend", "expression": "SUM(`retry_cost_eur`)"},
         {"displayName": "Output tokens", "expression": "SUM(`output_tokens`)"},
         {"displayName": "Weighted p50 latency", "expression": "SUM(`p50_x_calls`) / SUM(`calls`)"},
     ]},
    {"name": "ds_baseline", "displayName": "Human contact-centre baseline (12 months)", "queryLines": ql("""
SELECT month, reason, channel, contacts, aht_min * contacts AS aht_x_n, fcr_rate * contacts AS fcr_x_n, repeat_7d_rate * contacts AS repeat_x_n,
       truck_rolls, truck_roll_cost_eur, contact_cost_eur
FROM gold.care_baseline_monthly"""),
     "columns": [
         {"displayName": "Contacts", "expression": "SUM(`contacts`)"},
         {"displayName": "Care cost", "expression": "SUM(`contact_cost_eur`) + SUM(`truck_roll_cost_eur`)"},
         {"displayName": "FCR", "expression": "SUM(`fcr_x_n`) / SUM(`contacts`)"},
         {"displayName": "AHT minutes", "expression": "SUM(`aht_x_n`) / SUM(`contacts`)"},
         {"displayName": "Repeat within 7 days", "expression": "SUM(`repeat_x_n`) / SUM(`contacts`)"},
         {"displayName": "Truck rolls", "expression": "SUM(`truck_rolls`)"},
     ]},
    {"name": "ds_leak", "displayName": "Revenue assurance findings", "queryLines": ql("""
SELECT region, segment, value_tier, customer_id, misrated_calls, overcharge_eur_inc_vat FROM gold.revenue_assurance_findings"""),
     "columns": [
         {"displayName": "Customers affected", "expression": "COUNT(DISTINCT `customer_id`)"},
         {"displayName": "Owed to customers", "expression": "SUM(`overcharge_eur_inc_vat`)"},
         {"displayName": "Misrated calls", "expression": "SUM(`misrated_calls`)"},
     ]},
    {"name": "ds_ki", "displayName": "KI-2026-117 exposure", "queryLines": ql("SELECT region, routers_affected, remote_fix_success_rate FROM gold.ki117_exposure"),
     "columns": [{"displayName": "Routers affected", "expression": "SUM(`routers_affected`)"}]},
    {"name": "ds_eval", "displayName": "Latest evaluation of production traces", "queryLines": ql("""
SELECT scorer, pass_rate, n_traces, evaluated_at FROM ai.agent_evaluation
QUALIFY row_number() OVER (PARTITION BY scorer ORDER BY evaluated_at DESC) = 1""")},
    {"name": "ds_bench", "displayName": "Model benchmark", "queryLines": ql("""
SELECT use_case, model, quality_score, p50_latency_ms / 1000.0 AS p50_latency_s, cost_eur_per_call, benchmarked_at FROM ai.model_benchmark
QUALIFY row_number() OVER (PARTITION BY use_case, model ORDER BY benchmarked_at DESC) = 1""")},
    {"name": "ds_live", "displayName": "Live conversations (Lakebase → Lakehouse Sync)", "queryLines": ql("""
SELECT conversation_id, started_at, primary_intent, resolution, turns, ai_cost_eur, refunded_eur, truck_roll_avoided, guardrail_triggers
FROM observability.live_conversations ORDER BY started_at DESC LIMIT 50""")},
]


def w(name, spec, pos, ds=None, fields=None, disagg=False):
    widget = {"name": name, "spec": spec}
    if ds:
        widget["queries"] = [{"name": "main_query", "query": {"datasetName": ds, "fields": fields, "disaggregated": disagg}}]
    return {"widget": widget, "position": dict(zip(("x", "y", "width", "height"), pos))}


def text(name, lines, pos):
    return {"widget": {"name": name, "multilineTextboxSpec": {"lines": lines}}, "position": dict(zip(("x", "y", "width", "height"), pos))}


def counter(name, title, measure, fmt, pos, ds="ds_kpis", desc=None):
    fields = [{"name": f"measure({measure})", "expression": f"MEASURE(`{measure}`)"}]
    enc = {"value": {"fieldName": f"measure({measure})", "displayName": title, **({"format": fmt} if fmt else {})}}
    frame = {"showTitle": True, "title": title, **({"showDescription": True, "description": desc} if desc else {})}
    return w(name, {"version": 2, "widgetType": "counter", "encodings": enc, "frame": frame}, pos, ds, fields)


def annotations():
    return [{"type": "vertical-line", "encodings": {"x": {"dataValue": f"{d}T00:00:00.000", "dataType": "DATETIME"}, "label": {"value": l},
             "color": {"value": {"themeColorType": "visualizationColors", "position": 3 if "misconfig" in l else 1}}}} for d, l in RELEASES]


def line(name, title, ds, ys, pos, fmt=None, color=None, ann=True, desc=None):
    fields = [{"name": "daily(event_date)", "expression": 'DATE_TRUNC("DAY", `event_date`)'}]
    yfields = []
    for col, label in ys:
        fields.append({"name": f"measure({col})", "expression": f"MEASURE(`{col}`)"})
        yfields.append({"fieldName": f"measure({col})", "displayName": label})
    enc = {"x": {"fieldName": "daily(event_date)", "scale": {"type": "temporal"}, "displayName": "Day"},
           "y": {"scale": {"type": "quantitative"}, **({"format": fmt} if fmt else {}), **({"fields": yfields} if len(yfields) > 1 else yfields[0])}}
    if color:
        fields.append({"name": color, "expression": f"`{color}`"})
        enc["color"] = {"fieldName": color, "scale": {"type": "categorical", **({"mappings": AGENT_COLORS} if color == "agent_label" else {})}}
    spec = {"version": 3, "widgetType": "line", "encodings": enc,
            "frame": {"showTitle": True, "title": title, **({"showDescription": True, "description": desc} if desc else {})}}
    if ann and RELEASES:
        spec["annotations"] = annotations()
    return w(name, spec, pos, ds, fields)


def bar(name, title, ds, dim, measure, pos, fmt=None, color=None, label=None, stack=None, desc=None):
    fields = [{"name": dim, "expression": f"`{dim}`"}, {"name": f"measure({measure})", "expression": f"MEASURE(`{measure}`)"}]
    enc = {"x": {"fieldName": f"measure({measure})", "scale": {"type": "quantitative"}, "displayName": label or measure, **({"format": fmt} if fmt else {})},
           "y": {"fieldName": dim, "scale": {"type": "categorical"}, "displayName": dim}}
    if color:
        fields.append({"name": color, "expression": f"`{color}`"})
        enc["color"] = {"fieldName": color, "scale": {"type": "categorical", **({"mappings": AGENT_COLORS} if color == "agent_label" else {})}, "displayName": color}
    elif dim == "agent_label":
        enc["color"] = {"fieldName": dim, "scale": {"type": "categorical", "mappings": AGENT_COLORS}}
    spec = {"version": 3, "widgetType": "bar", "encodings": enc,
            "frame": {"showTitle": True, "title": title, **({"showDescription": True, "description": desc} if desc else {})}}
    if stack:
        spec["mark"] = {"layout": stack}
    return w(name, spec, pos, ds, fields)


def table(name, title, ds, cols, pos):
    return w(name, {"version": 2, "widgetType": "table", "encodings": {"columns": [{"fieldName": c, "displayName": d} for c, d in cols]},
                    "frame": {"showTitle": True, "title": title}}, pos, ds, [{"name": c, "expression": f"`{c}`"} for c, _ in cols], True)


business = [
    text("b_title", ["## Business outcomes · AI customer care\n", "\n",
                     "45-day AI pilot (synthetic) + live conversations · containment, cost to serve, refunds and engineer visits avoided. "
                     "Sample = 10,000 customers (×140 for company-wide)."], (0, 0, 12, 2)),
    counter("b_k1", "AI-handled interactions", "Interactions", NUM, (0, 2, 2, 3)),
    counter("b_k2", "Containment (resolved by AI)", "Containment", PCT, (2, 2, 2, 3)),
    counter("b_k3", "Human cost avoided", "Human cost avoided", EUR, (4, 2, 2, 3)),
    counter("b_k4", "Engineer visits avoided", "Truck rolls avoided", NUM, (6, 2, 2, 3)),
    counter("b_k5", "Net benefit (avoided − AI cost)", "Net benefit", EUR, (8, 2, 2, 3), desc="Human cost avoided + €95 per truck roll avoided − AI cost"),
    counter("b_k6", "AI cost per interaction", "AI cost per interaction", EUR4, (10, 2, 2, 3)),
    line("b_trend", "Containment per day · with AI releases", "ds_kpis", [("Containment", "Containment")], (0, 5, 8, 6), fmt=PCT,
         desc="Vertical lines = releases (prompt v2 after evaluation, a routing misconfiguration and its rollback)"),
    bar("b_intent", "Containment by intent", "ds_kpis", "primary_intent", "Containment", (8, 5, 4, 6), fmt=PCT, label="Containment"),
    bar("b_leak", "Revenue assurance · owed to customers by region (legacy rating code)", "ds_leak", "region", "Owed to customers", (0, 11, 6, 5), fmt=EUR,
        label="Owed (€, sample)", desc="Calls rated NFX_LEGACY_OOB on unlimited plans — the Billing agent refunds them one by one; this view sizes the fix."),
    bar("b_ki", "KI-2026-117 · routers with WiFi down after firmware 3.4.2", "ds_ki", "region", "Routers affected", (6, 11, 6, 5), label="Routers"),
    bar("b_base_cost", "Human baseline · annual care cost by contact reason", "ds_baseline", "reason", "Care cost", (0, 16, 6, 5), fmt=EUR, label="Cost (€, 12 m)"),
    bar("b_base_fcr", "Human baseline · first-contact resolution by reason", "ds_baseline", "reason", "FCR", (6, 16, 6, 5), fmt=PCT, label="FCR"),
    table("b_live", "Live conversations (written by the agents to Lakebase, synced back to Unity Catalog)", "ds_live",
          [("conversation_id", "Conversation"), ("started_at", "Started"), ("primary_intent", "Intent"), ("resolution", "Outcome"), ("turns", "Turns"),
           ("ai_cost_eur", "AI cost €"), ("refunded_eur", "Refund €"), ("truck_roll_avoided", "Truck roll avoided"), ("guardrail_triggers", "Guardrails")], (0, 21, 12, 5)),
]

technical = [
    text("t_title", ["## AI operations · quality, reliability, latency\n", "\n",
                     "Every step is traced in MLflow (Delta tables in Unity Catalog); production traces are evaluated daily by LLM judges + code scorers."], (0, 0, 12, 2)),
    counter("t_k1", "LLM calls", "LLM calls", NUM, (0, 2, 3, 3), ds="ds_steps"),
    counter("t_k2", "Failure / retry rate", "Failure rate", PCT, (3, 2, 3, 3), ds="ds_steps"),
    counter("t_k3", "Weighted p50 LLM latency", "Weighted p50 latency", MS, (6, 2, 3, 3), ds="ds_steps"),
    counter("t_k4", "Multi-intent conversations", "Multi-intent share", PCT, (9, 2, 3, 3)),
    line("t_err", "Failure / retry rate per day (retry storm after a fallback misconfiguration)", "ds_steps", [("Failure rate", "Failure rate")], (0, 5, 6, 5), fmt=PCT),
    bar("t_mix", "Models served per agent (Unity AI Gateway routing)", "ds_steps", "agent_label", "LLM calls", (6, 5, 6, 5), color="model", stack="stack-100"),
    table("t_eval", "Latest evaluation of production traces (pass rate per scorer)", "ds_eval",
          [("scorer", "Scorer"), ("pass_rate", "Pass rate"), ("n_traces", "Traces"), ("evaluated_at", "Evaluated at")], (0, 10, 6, 6)),
    table("t_bench", "Model benchmark (golden case, MLflow scorers)", "ds_bench",
          [("use_case", "Use case"), ("model", "Model"), ("quality_score", "Quality"), ("p50_latency_s", "p50 (s)"), ("cost_eur_per_call", "€ / call")], (6, 10, 6, 6)),
]

cost = [
    text("c_title", ["## AI cost · showback by agent and model\n", "\n", "Cost attributed per agent / model from request tags and token usage; retry overspend isolated."], (0, 0, 12, 2)),
    counter("c_k1", "AI cost", "AI cost", EUR, (0, 2, 4, 3)),
    counter("c_k2", "Retry overspend", "Retry overspend", EUR, (4, 2, 4, 3), ds="ds_steps"),
    counter("c_k3", "Refunds paid to customers", "Refunds to customers", EUR, (8, 2, 4, 3)),
    line("c_daily", "AI cost per day and agent", "ds_steps", [("Step cost", "Cost €")], (0, 5, 8, 6), fmt=EUR, color="agent_label"),
    bar("c_agent", "Cost by agent", "ds_steps", "agent_label", "Step cost", (8, 5, 4, 6), fmt=EUR, label="Cost €"),
    bar("c_model", "Cost by model", "ds_steps", "model", "Step cost", (0, 11, 6, 5), fmt=EUR, label="Cost €"),
    bar("c_channel", "AI cost per interaction by channel", "ds_kpis", "channel", "AI cost per interaction", (6, 11, 6, 5), fmt=EUR4, label="€ / interaction"),
]

filters = [
    {"widget": {"name": "f_date", "queries": [
        {"name": "f_date_kpis", "query": {"datasetName": "ds_kpis", "fields": [{"name": "event_date", "expression": "`event_date`"}], "disaggregated": False}},
        {"name": "f_date_steps", "query": {"datasetName": "ds_steps", "fields": [{"name": "event_date", "expression": "`event_date`"}], "disaggregated": False}}],
        "spec": {"version": 2, "widgetType": "filter-date-range-picker", "encodings": {"fields": [
            {"fieldName": "event_date", "queryName": "f_date_kpis"}, {"fieldName": "event_date", "queryName": "f_date_steps"}]},
            "frame": {"showTitle": True, "title": "Period"}}}, "position": {"x": 0, "y": 0, "width": 2, "height": 2}},
    {"widget": {"name": "f_channel", "queries": [
        {"name": "f_ch_kpis", "query": {"datasetName": "ds_kpis", "fields": [{"name": "channel", "expression": "`channel`"}], "disaggregated": False}},
        {"name": "f_ch_base", "query": {"datasetName": "ds_baseline", "fields": [{"name": "channel", "expression": "`channel`"}], "disaggregated": False}}],
        "spec": {"version": 2, "widgetType": "filter-multi-select", "encodings": {"fields": [
            {"fieldName": "channel", "queryName": "f_ch_kpis"}, {"fieldName": "channel", "queryName": "f_ch_base"}]},
            "frame": {"showTitle": True, "title": "Channel"}}}, "position": {"x": 2, "y": 0, "width": 2, "height": 2}},
    {"widget": {"name": "f_source", "queries": [
        {"name": "f_src_kpis", "query": {"datasetName": "ds_kpis", "fields": [{"name": "source", "expression": "`source`"}], "disaggregated": False}},
        {"name": "f_src_steps", "query": {"datasetName": "ds_steps", "fields": [{"name": "source", "expression": "`source`"}], "disaggregated": False}}],
        "spec": {"version": 2, "widgetType": "filter-multi-select", "encodings": {"fields": [
            {"fieldName": "source", "queryName": "f_src_kpis"}, {"fieldName": "source", "queryName": "f_src_steps"}]},
            "frame": {"showTitle": True, "title": "Pilot / live"}}}, "position": {"x": 4, "y": 0, "width": 2, "height": 2}},
]

dash = {
    "datasets": datasets,
    "pages": [
        {"name": "business", "displayName": "Business outcomes", "pageType": "PAGE_TYPE_CANVAS", "layoutVersion": "GRID_V1", "layout": business},
        {"name": "technical", "displayName": "AI operations", "pageType": "PAGE_TYPE_CANVAS", "layoutVersion": "GRID_V1", "layout": technical},
        {"name": "cost", "displayName": "AI cost", "pageType": "PAGE_TYPE_CANVAS", "layoutVersion": "GRID_V1", "layout": cost},
        {"name": "filters", "displayName": "Filters", "pageType": "PAGE_TYPE_GLOBAL_FILTERS", "layout": filters},
    ],
    "uiSettings": {"theme": {
        "canvasBackgroundColor": {"light": "#F5F4FB", "dark": "#0E0B26"},
        "widgetBackgroundColor": {"light": "#FFFFFF", "dark": "#15123A"},
        "widgetBorderColor": {"light": "#FFFFFF", "dark": "#15123A"},
        "fontColor": {"light": "#14142B", "dark": "#ECEBFF"},
        "selectionColor": {"light": "#5B2EFF", "dark": "#00C2A8"},
        "visualizationColors": ["#5B2EFF", "#00A88F", "#E66C64", "#3987E5", "#C98500", "#9085E9", "#199E70", "#D95926"],
        "widgetHeaderAlignment": "LEFT", "fontFamily": "Inter", "widgetCornerRadius": 12}},
}

if __name__ == "__main__":
    out = HERE / "viewo_agentic_care.lvdash.json"
    out.write_text(json.dumps(dash, ensure_ascii=False, indent=1))
    print("wrote", out)
