import { useEffect, useState } from "react";
import { Boxes, ChevronLeft, ChevronRight, Database, ExternalLink, Layers, MousePointerClick, Play, Server, Workflow } from "lucide-react";
import { getJSON, num } from "../lib/api";
import { Card } from "./Insights";

/* Architecture tab: the whole solution on one diagram. Click a component to see what it does, how it is deployed and the talk
   track; "Follow one call" highlights the components involved in each step of the golden call. Live inventory from /api/architecture. */

type Node = { id: string; x: number; y: number; w: number; h: number; title: string; sub: string; color?: string; group?: boolean };
type Detail = { what: string; deployed: string; facts: string[]; say: string };

const ORCH = "var(--color-agent-orch)", BILL = "var(--color-agent-bill)", TECH = "var(--color-agent-tech)", ACC = "var(--color-accent)", BRAND = "#7c5cff";

const LANES: [number, number, string][] = [
  [8, 92, "Channels & users"], [104, 136, "AI Runtime · Databricks App"], [248, 100, "AI integration"],
  [356, 92, "Operational serving · Lakebase"], [456, 92, "Lakehouse · Lakeflow + UC"], [556, 58, "Sources"],
];

const NODES: Node[] = [
  { id: "caller", x: 150, y: 22, w: 210, h: 62, title: "Customer call", sub: "voice · Azure AI Speech STT/TTS" },
  { id: "ui", x: 390, y: 22, w: 250, h: 62, title: "Viewo app (React)", sub: "live call · agentic brain · consoles" },
  { id: "users", x: 670, y: 22, w: 250, h: 62, title: "Supervisors & analysts", sub: "Governance tab · Genie · dashboard" },
  { id: "backend", x: 150, y: 112, w: 770, h: 122, title: "viewo-care-agent · FastAPI + LangGraph · the orchestrator dispatches the specialists in parallel", sub: "", group: true },
  { id: "orch", x: 165, y: 146, w: 210, h: 76, title: "Orchestrator", sub: "perceive → verify → dispatch → compose", color: ORCH },
  { id: "billing", x: 390, y: 146, w: 170, h: 76, title: "Billing agent", sub: "evidence → refund ≤ €50", color: BILL },
  { id: "tech", x: 575, y: 146, w: 170, h: 76, title: "Tech Support agent", sub: "telemetry + RAG → reboot", color: TECH },
  { id: "guard", x: 760, y: 146, w: 148, h: 76, title: "Rules in code", sub: "PIN hash · consent · limits" },
  { id: "gateway", x: 150, y: 262, w: 250, h: 78, title: "Unity AI Gateway", sub: "5 model services · routing · fallbacks · policies", color: BRAND },
  { id: "mcp", x: 415, y: 262, w: 230, h: 78, title: "MCP server (Databricks App)", sub: "viewo-bss-oss-mcp · CRM · BSS · OSS tools", color: ACC },
  { id: "search", x: 660, y: 262, w: 125, h: 78, title: "AI Search", sub: "hybrid RAG · manual + KB" },
  { id: "mlflow", x: 800, y: 262, w: 120, h: 78, title: "MLflow 3", sub: "traces · judges" },
  { id: "lakebase", x: 150, y: 368, w: 770, h: 72, title: "Lakebase Postgres (autoscaling 0.5–2 CU)", sub: "", group: true },
  { id: "serving", x: 165, y: 394, w: 240, h: 38, title: "serving.* · 4 synced tables", sub: "" },
  { id: "bssops", x: 420, y: 394, w: 235, h: 38, title: "bss_ops.* · claims · tickets · actions", sub: "" },
  { id: "agentstate", x: 670, y: 394, w: 238, h: 38, title: "agent_state.* · sessions · steps", sub: "" },
  { id: "lakeflow", x: 150, y: 468, w: 370, h: 72, title: "Lakeflow Spark Declarative Pipeline", sub: "bronze → silver → gold · Auto Loader · AUTO CDC · expectations" },
  { id: "uc", x: 535, y: 468, w: 190, h: 72, title: "Unity Catalog", sub: "tags · masks · grants · lineage" },
  { id: "genie", x: 740, y: 468, w: 180, h: 72, title: "Genie + AI/BI", sub: "governed analytics · alerts" },
  { id: "sources", x: 150, y: 566, w: 770, h: 40, title: "Landing volume · CRM CSV · CDR JSON · invoices Parquet · PDF bills · router telemetry · manuals · contacts", sub: "" },
  { id: "ops", x: 945, y: 112, w: 245, h: 122, title: "Everything as code", sub: "1 bundle · jobs: daily · benchmark · demo-prepare" },
  { id: "models", x: 945, y: 262, w: 245, h: 78, title: "Foundation models", sub: "Claude Haiku/Sonnet/Opus 5.5 · gpt-oss · Llama" },
  { id: "sync", x: 945, y: 368, w: 245, h: 72, title: "Lakehouse Sync (CDC)", sub: "Lakebase writes → UC Delta history" },
  { id: "eval", x: 945, y: 468, w: 245, h: 72, title: "Daily evaluation", sub: "code scorers + LLM judges on real traces" },
];

// [from, to, label?, explicit path?] · without a path the arrow joins the facing edges (straight when they overlap, elbow otherwise)
const EDGES: [string, string, string?, string?][] = [
  ["caller", "ui"], ["users", "ui"], ["ui", "orch", "SSE"], ["orch", "gateway", "LLM"], ["billing", "mcp", "tools"], ["tech", "search", "RAG"],
  ["backend", "mlflow", "traces"], ["backend", "agentstate"],
  ["gateway", "models", "routing · fallbacks", "M275,340 L275,351 L1067,351 L1067,344"],
  ["mcp", "serving", "reads ~5 ms", "M440,340 L440,358 L412,358 L412,413 L409,413"], ["mcp", "bssops", "writes"],
  ["lakeflow", "serving", "synced tables"], ["lakebase", "sync"], ["sync", "uc", "Delta history"], ["lakeflow", "uc"], ["uc", "genie"],
  ["sources", "lakeflow", "Auto Loader"], ["mlflow", "eval", "", "M920,301 L933,301 L933,504 L941,504"],
];

const DETAILS: Record<string, Detail> = {
  caller: { what: "The customer calls in plain speech. Azure AI Speech transcribes in real time (barge-in supported) and speaks the reply with a neural voice.", deployed: "Browser SDK with a 10-minute token issued by the app (/api/speech/token); the subscription key stays in a Databricks secret.", facts: ["caller identified by the calling number (ANI)", "Spanish and English callers", "first answer < 3 s"], say: "The customer just talks — no IVR menu, no queue." },
  ui: { what: "The single front end: the live call with the agentic brain, AI Factory, Governance & Observability, this Architecture view and Demo control.", deployed: "React + Vite build served by the FastAPI app (apps/care_agent/static).", facts: ["every agent step streamed with Server-Sent Events", "evidence: the highlighted line on the PDF bill", "supervisor thumbs up/down → MLflow feedback"], say: "What you see on screen is what the agents are actually doing, step by step." },
  users: { what: "Supervisors and analysts use the same governed data: conversations, claims, cost per agent, Genie questions in plain English.", deployed: "Governance tab (Lakebase + UC views), Genie space care-revenue-assurance, AI/BI dashboard, SQL alerts.", facts: ["€0.69 M/yr over-billing found by Genie", "retry-storm alert", "cost per agent and model"], say: "The managers ask the data directly — same copy the agents use." },
  backend: { what: "One Databricks App runs the multi-agent system: a LangGraph state machine with deterministic steps (identity, consent, limits) and agentic steps (planning, reasoning, composing).", deployed: "App viewo-care-agent (resources/06_apps.yml) · its service principal has only the grants declared in the bundle.", facts: ["session memory in Lakebase (any instance can continue a call)", "per-step cost and tokens", "agents call model services, never a model"], say: "Agents where judgement helps, code where rules must hold." },
  orch: { what: "Understands every intent and the sentiment, verifies identity, dispatches the specialists in parallel and composes one spoken answer.", deployed: "care/agents/orchestrator.py · model services intent_llm (perception) and orchestrator_llm (composition).", facts: ["two problems → two agents at once", "interim message at ~3 s so the caller is never in silence", "amounts, references and times computed in code, in the caller's language"], say: "One conversation, several experts behind it." },
  billing: { what: "Explains the bill and fixes it: gathers invoices, lines, CDRs, price changes and the PDF evidence, then registers a refund only when a call record proves it.", deployed: "care/agents/billing.py · tools bss_* over MCP · model service billing_reasoning_llm (custom policy: registered agents only).", facts: ["€2.53 = €1.98 notified price rise + €0.55 wrong charge", "refund ≤ €50 automatic, above → human", "100 % refunds with evidence (daily evaluation)"], say: "It doesn't just explain the bill — it corrects it, with proof." },
  tech: { what: "Diagnoses the router from telemetry, matches the known issue, reads the manual (RAG) and proposes the remote fix — executed only after the customer says yes.", deployed: "care/agents/tech_support.py · tools oss_* + kb_search · model service wifi_support_llm.", facts: ["firmware 3.4.2 auto-update → WiFi radio off (KI-2026-117)", "92 % remote-fix rate", "7,700 routers affected at Viewo scale"], say: "The €95 engineer visit we don't send." },
  guard: { what: "The rules the AI cannot break live in code, not in a prompt: PIN compared as a hash, nothing shared before identity, consent before any remote action, refund limit, PII redaction.", deployed: "care/guardrails.py + crm_verify_identity (MCP) · unit tests + code scorers in the daily evaluation.", facts: ["the agents never see the PIN", "tools not assigned to an agent are never called", "consent ALLOW/DENY visible in the brain"], say: "If it matters legally or financially, it's deterministic." },
  gateway: { what: "Every LLM call goes through a Unity AI Gateway model service: a UC securable with traffic split, fallbacks, rate limits, inference tables and service policies.", deployed: "resources/04_ai_gateway.yml (rendered from gateway/render_model_services.py) + scripts/attach_service_policies.py.", facts: ["Jailbreak policy on intent_llm: 10/10 attacks blocked, 16/16 genuine allowed", "registered-agent policy on billing_reasoning_llm", "Opus → Sonnet routing change: 14.7 s → 7.1 s, half the cost"], say: "Changing the model is one line of config, measured by a benchmark." },
  mcp: { what: "Viewo's systems exposed as MCP tools: identify the caller by DNI and verify them by PIN, invoices, CDRs, price changes, router status, known issues, incidents, refunds, tickets, remote reboot.", deployed: "App viewo-bss-oss-mcp (Streamable HTTP) · reads Lakebase serving.*, owns bss_ops.* · supervisor tools assigned to no agent.", facts: ["tools discovered live (tools/list)", "each agent sees only its tools (Agent Registry)", "swap a tool's implementation for the real BSS API without touching agents"], say: "The agents never touch your systems directly — only these governed tools." },
  search: { what: "Hybrid (semantic + keyword) search over the router manual and internal KB, with page citations.", deployed: "resources/05_ai_search.yml · Delta Sync index on gold.kb_chunks (CDF) · managed embeddings.", facts: ["PDF manual → ai_parse_document → section-aware chunks", "answers cite the manual page"], say: "Answers grounded in your own documentation." },
  mlflow: { what: "Every turn is an MLflow trace (spans for LLM, tool, RAG, guardrail) stored as Delta tables in Unity Catalog, linked to the agent version.", deployed: "experiment with UC trace location (tools/setup_mlflow.py) · observability.viewo_traces_*.", facts: ["supervisor feedback attached to traces", "judges run on these traces daily", "prompts versioned in UC"], say: "Every decision is auditable after the fact." },
  lakebase: { what: "Managed Postgres for the operational hot path: millisecond lookups for the tools, the writes the agents make, and session memory.", deployed: "resources/03_lakebase.yml · project viewo-care · autoscaling 0.5–2 CU · scale to zero.", facts: ["≈ 5 ms per lookup", "each app owns its schema (least privilege)"], say: "A voice call never waits on the billing system." },
  serving: { what: "customer_360, billing_invoices, billing_cdrs and router_status synced from gold Delta tables.", deployed: "postgres_synced_tables (SNAPSHOT) re-synced by the jobs after each pipeline update.", facts: ["PIN only as a hash, IBAN last 4", "daily refresh; agent writes are live"], say: "The same gold data, served in milliseconds." },
  bssops: { what: "What the agents do in the business: refund claims, technical tickets, remote actions.", deployed: "schema created and owned by the MCP app's service principal (apps/bss_oss_mcp/db.py).", facts: ["streamed to UC by Lakehouse Sync", "Demo control can empty it; the UC history keeps the audit trail"], say: "Every action the AI takes is a record you can audit." },
  agentstate: { what: "Session memory (so any instance can continue a call), one row per conversation with business KPIs, one row per agent step with tokens, latency and cost.", deployed: "schema owned by the agent app (care/state.py).", facts: ["feeds the Governance tab and the dashboard", "containment, refunds, truck rolls avoided"], say: "Business KPIs are computed from what actually happened." },
  lakeflow: { what: "12 raw feeds become governed data products: Auto Loader streaming ingestion, AUTO CDC on CRM changes, 11 expectations, document AI on PDF bills, section-aware knowledge chunks.", deployed: "resources/02_pipeline.yml · pipelines/transformations/01_bronze.sql, 02_silver.sql, 03_gold.sql · serverless.", facts: ["first run dropped 45,758 malformed telemetry rows (expectations)", "ai_parse_document + ai_extract with bounding boxes", "selective refresh used by Demo control"], say: "One pipeline feeds the agents, Genie and the dashboard." },
  uc: { what: "One catalog for data, models, prompts, model services, functions and traces: classification tags, column masks, least-privilege grants, lineage.", deployed: "resources/01_foundation.yml · sql/20_governance.sql · sql/10_ai_factory_registries.sql.", facts: ["raw PII only in bronze, granted to no one", "app principals with explicit grants", "agent, tool and routing registries as tables"], say: "Governed once, used everywhere." },
  genie: { what: "Genie answers business questions in plain English over gold + live ops data; the AI/BI dashboard tracks containment, cost, visits avoided; alerts fire on retry storms and cost anomalies.", deployed: "resources/07_genie.yml, 08_dashboard.yml, 10_alerts.yml · genie/care_revenue_assurance.json.", facts: ["SQL shown and auditable", "×140 scale-up instruction for company-wide answers"], say: "Revenue assurance gets the answer, not a ticket to the data team." },
  sources: { what: "What Viewo's systems would drop: CRM change extracts, rated CDRs, invoices, PDF bills, router telemetry, known issues, incidents, manuals, 12 months of contacts, 45 days of pilot telemetry.", deployed: "UC volume viewo_care.raw.landing · data_gen/generate.py (synthetic, seed 42) · data_gen/network.py (re-anchored per demo day).", facts: ["10 k customers, 127 k CDRs, 60 k invoices", "dirty rows on purpose", "fictional operator, synthetic data"], say: "In the pilot, these become your extracts — nothing else changes." },
  ops: { what: "Catalog, schemas, pipeline, Lakebase, model services, AI Search, apps, Genie, dashboard, alerts and jobs are declared in one Declarative Automation Bundle.", deployed: "databricks.yml + resources/*.yml · jobs: viewo-care-daily, viewo-care-benchmark, viewo-demo-prepare.", facts: ["bundle deploy + policies script = full environment", "daily: ingest → refresh serving → evaluate"], say: "Reproducible in a new workspace in an afternoon." },
  models: { what: "Pay-per-token foundation models behind the model services; agents never name a concrete model.", deployed: "system.ai.* destinations in the routing table (A/B split + fallbacks).", facts: ["Haiku for perception, Sonnet for reasoning", "fallbacks across providers"], say: "No lock-in: the benchmark decides." },
  sync: { what: "Change data capture from Lakebase to Unity Catalog: every insert, update and delete of the operational tables lands in Delta history tables.", deployed: "scripts/lakebase_setup.py (CDF configs) → viewo_care.ops.lb_*_history → observability views.", facts: ["claims and conversations next to the pilot history", "a reset is also recorded"], say: "Operational and analytical data without ETL in between." },
  eval: { what: "A daily job scores the latest production traces: code scorers for the hard rules and LLM judges for safety, scope, language, empathy, no internal data — calibrated both ways.", deployed: "notebooks/02_evaluate_agents.py · task 3 of viewo-care-daily · results in ai.agent_evaluation.", facts: ["business rules 1.00", "calibration 5/5 known-bad failed · 6/6 known-good passed", "rationales read before deciding what to fix"], say: "We evaluate the evaluator." },
};

const STEPS: { t: string; d: string; nodes: string[] }[] = [
  { t: "1 · Alex speaks", d: "“My bill is higher and my WiFi has been down since last night.” Speech → text; the orchestrator reads intents and sentiment through intent_llm (Jailbreak policy) and asks for the DNI — it does not know who is calling yet.", nodes: ["caller", "ui", "orch", "gateway", "models"] },
  { t: "2 · Identity", d: "Two deterministic steps: Alex gives the DNI and crm_identify_by_national_id finds the account by its hash (no name is used before this); then the PIN, and crm_verify_identity compares a hash in the MCP server — neither ever reaches a model. Nothing is shared before this.", nodes: ["orch", "guard", "mcp", "serving"] },
  { t: "3 · Parallel specialists", d: "Two intents → the Billing and Tech Support agents start at the same time; an interim message is spoken at ~3 s.", nodes: ["orch", "billing", "tech", "ui"] },
  { t: "4 · The bill", d: "Invoices, lines, CDRs, price changes and the PDF evidence in ~5 ms lookups: €1.98 notified price rise + €0.55 wrongly charged call → refund claim (≤ €50, auto-approved) written to bss_ops.", nodes: ["billing", "gateway", "mcp", "serving", "bssops", "guard"] },
  { t: "5 · The router", d: "Telemetry: firmware auto-update at 20:52, WiFi radio failed at 21:07; known issue KI-2026-117; the manual via hybrid search. Proposes a remote reboot.", nodes: ["tech", "mcp", "serving", "search"] },
  { t: "6 · One answer", d: "The orchestrator composes one spoken reply; amounts, the claim reference and the time are computed in code, in the customer's language.", nodes: ["orch", "gateway", "ui", "caller"] },
  { t: "7 · Consent → action", d: "“Yes, go ahead.” Consent is checked in code, the reboot runs, the ticket is opened and resolved.", nodes: ["caller", "tech", "guard", "mcp", "bssops"] },
  { t: "8 · Audit & learn", d: "Every step is an MLflow trace in UC; Lakehouse Sync streams the writes to Delta; Genie, the dashboard and tomorrow's evaluation read them.", nodes: ["mlflow", "agentstate", "sync", "uc", "genie", "eval", "users"] },
];

const byId = Object.fromEntries(NODES.map((n) => [n.id, n]));

function edgePath(a: Node, b: Node): string {
  const yo = [Math.max(a.y, b.y), Math.min(a.y + a.h, b.y + b.h)], xo = [Math.max(a.x, b.x), Math.min(a.x + a.w, b.x + b.w)];
  if (yo[0] < yo[1] && (a.x + a.w <= b.x || b.x + b.w <= a.x)) { // side by side → horizontal
    const y = (yo[0] + yo[1]) / 2;
    return a.x < b.x ? `M${a.x + a.w},${y} L${b.x - 4},${y}` : `M${a.x},${y} L${b.x + b.w + 4},${y}`;
  }
  const down = a.y < b.y;
  if (xo[0] < xo[1]) { // stacked → vertical
    const x = (xo[0] + xo[1]) / 2;
    return down ? `M${x},${a.y + a.h} L${x},${b.y - 4}` : `M${x},${a.y} L${x},${b.y + b.h + 4}`;
  }
  const ax = a.x + a.w / 2, bx = b.x + b.w / 2, y1 = down ? a.y + a.h : a.y, y2 = down ? b.y - 4 : b.y + b.h + 4, my = (y1 + y2) / 2;
  return `M${ax},${y1} L${ax},${my} L${bx},${my} L${bx},${y2}`;
}

export function ArchitectureView() {
  const [sel, setSel] = useState<string>("backend");
  const [step, setStep] = useState<number | null>(null);
  const [live, setLive] = useState<any>();
  useEffect(() => { getJSON<any>("/api/architecture").then(setLive).catch(() => setLive({})); }, []);
  const lit = step != null ? new Set(STEPS[step].nodes) : null;
  const det = DETAILS[sel];
  const node = byId[sel];

  return (
    <div className="p-5 grid grid-cols-12 gap-4">
      <div className="col-span-12 flex items-center justify-between">
        <div><div className="text-[18px] font-semibold">Architecture · how it works and what is deployed</div>
          <div className="text-[12px] text-[var(--color-ink-3)]">One platform, one copy of the data: Lakeflow → Unity Catalog → Lakebase → agents on Databricks Apps → Unity AI Gateway → MLflow → Genie. Click any component.</div></div>
        <div className="flex gap-2">
          {[["Unity Catalog", live?.links?.catalog], ["AI Gateway", live?.links?.gateway], ["MLflow traces", live?.links?.experiment], ["Genie", live?.links?.genie]].map(([l, u]) =>
            u ? <a key={l} href={u} target="_blank" rel="noreferrer" className="text-[12px] px-3 py-1.5 rounded-lg border border-white/15 hover:border-[var(--color-accent)] inline-flex items-center gap-1.5">{l}<ExternalLink size={11} /></a> : null)}
        </div>
      </div>

      <Card className="col-span-8" title="Solution architecture" icon={Layers}
        right={<span className="text-[10.5px] text-[var(--color-ink-3)] inline-flex items-center gap-1"><MousePointerClick size={12} />click a box · or follow one call →</span>}>
        <svg viewBox="0 0 1200 616" className="w-full h-auto select-none" role="img" aria-label="Solution architecture diagram">
          <defs>
            <marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="rgba(185,179,230,.55)" /></marker>
            <marker id="arr-lit" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#00c2a8" /></marker>
          </defs>
          {LANES.map(([y, h, label]) => (
            <g key={label}>
              <rect x={4} y={y} width={1192} height={h} rx={12} fill="rgba(255,255,255,0.018)" stroke="rgba(160,150,240,0.08)" />
              <text x={14} y={y + h / 2} fontSize={10} fill="var(--color-ink-3)" letterSpacing="0.08em" dominantBaseline="middle">
                {label.split(" · ").map((p, i) => <tspan key={i} x={14} dy={i === 0 ? (label.includes(" · ") ? -6 : 0) : 13}>{p.toUpperCase()}</tspan>)}
              </text>
            </g>
          ))}
          {EDGES.map(([f, t, , path], i) => {
            const on = lit ? lit.has(f) && lit.has(t) : false;
            return <path key={i} d={path ?? edgePath(byId[f], byId[t])} fill="none" stroke={on ? "#00c2a8" : "rgba(185,179,230,.35)"} strokeWidth={on ? 2 : 1.3}
              className={on ? "flow" : ""} markerEnd={`url(#${on ? "arr-lit" : "arr"})`} />;
          })}
          {NODES.map((n) => {
            const active = sel === n.id, dim = lit && !lit.has(n.id) && !n.group;
            const glow = lit?.has(n.id);
            return (
              <g key={n.id} onClick={(e) => { e.stopPropagation(); setSel(n.id); }} className="cursor-pointer" opacity={dim ? 0.35 : 1} role="button" aria-label={n.title}>
                <rect x={n.x} y={n.y} width={n.w} height={n.h} rx={n.group ? 14 : 10}
                  fill={n.group ? "rgba(91,46,255,0.06)" : "rgba(19,16,54,0.92)"}
                  stroke={active ? "#00c2a8" : glow ? "#00c2a8" : n.color ?? "rgba(160,150,240,0.28)"} strokeWidth={active || glow ? 2 : n.color ? 1.6 : 1}
                  strokeDasharray={n.group ? "5 4" : undefined} />
                {n.color && !n.group && <rect x={n.x} y={n.y} width={4} height={n.h} rx={2} fill={n.color} />}
                <text x={n.x + (n.group ? 14 : 12)} y={n.y + (n.group ? 18 : n.sub ? n.h / 2 - 5 : n.h / 2 + 4)} fontSize={n.group ? 11 : 12.5} fontWeight={600}
                  fill={n.group ? "var(--color-ink-2)" : "var(--color-ink)"}>{n.title}</text>
                {n.sub && <text x={n.x + 12} y={n.y + n.h / 2 + 12} fontSize={9.6} fill="var(--color-ink-3)">{n.sub}</text>}
              </g>
            );
          })}
          {EDGES.map(([f, t, label, path], i) => { // labels on top of the boxes, next to the arrow head (or at the first bend)
            if (!label) return null;
            const on = lit ? lit.has(f) && lit.has(t) : false;
            const m = (path ?? edgePath(byId[f], byId[t])).match(/[-\d.]+/g)!.map(Number);
            const [x, y] = m.length > 4 ? [m[2] + 5, m[3] - 3] : m[0] === m[2] ? [m[2] + 5, m[3] + (m[3] > m[1] ? -6 : 14)] : [(m[0] + m[2]) / 2 - 8, m[1] - 4];
            return <text key={`l${i}`} x={x} y={y} fontSize={9} fill={on ? "#00c2a8" : "var(--color-ink-2)"} stroke="#0f0c2b" strokeWidth={3} paintOrder="stroke">{label}</text>;
          })}
        </svg>
      </Card>

      <Card className="col-span-4" title={node?.title ?? "Component"} icon={Boxes}>
        {det && <div className="space-y-3 text-[12.5px] fade-up" key={sel}>
          <p className="text-[var(--color-ink)] leading-relaxed">{det.what}</p>
          <div><div className="card-title mb-1">Deployed as</div><p className="text-[var(--color-ink-2)] text-[12px] leading-relaxed">{det.deployed}</p></div>
          <div><div className="card-title mb-1">Facts</div><ul className="space-y-1">{det.facts.map((f) => <li key={f} className="text-[12px] text-[var(--color-ink-2)] flex gap-1.5"><span className="text-[var(--color-accent)]">▸</span>{f}</li>)}</ul></div>
          <div className="rounded-xl border border-[var(--color-accent)]/40 bg-[var(--color-accent)]/5 px-3 py-2"><div className="card-title mb-0.5 !text-[var(--color-accent)]">Say it in one line</div><p className="text-[12.5px] italic">“{det.say}”</p></div>
        </div>}
      </Card>

      <Card className="col-span-8" title="Follow one call · the golden case through the architecture" icon={Workflow}
        right={<div className="flex items-center gap-1.5">
          <button aria-label="Previous step" disabled={step == null || step === 0} onClick={() => setStep((s) => (s ?? 1) - 1)} className="p-1 rounded hover:bg-white/10 disabled:opacity-30"><ChevronLeft size={15} /></button>
          <button onClick={() => setStep((s) => (s == null ? 0 : null))} className="text-[11px] px-2.5 py-1 rounded-lg bg-[var(--color-brand)] inline-flex items-center gap-1"><Play size={11} />{step == null ? "Start" : "Stop"}</button>
          <button aria-label="Next step" disabled={step === STEPS.length - 1} onClick={() => setStep((s) => (s == null ? 0 : s + 1))} className="p-1 rounded hover:bg-white/10 disabled:opacity-30"><ChevronRight size={15} /></button>
        </div>}>
        <div className="grid grid-cols-4 gap-2">
          {STEPS.map((s, i) => (
            <button key={s.t} onClick={() => setStep(i)} className={`text-left rounded-xl border px-3 py-2 transition ${step === i ? "border-[var(--color-accent)] bg-[var(--color-accent)]/5" : "border-white/10 hover:border-white/25"}`}>
              <div className="text-[12px] font-semibold">{s.t}</div>
              <div className={`text-[11px] leading-snug mt-0.5 ${step === i ? "text-[var(--color-ink)]" : "text-[var(--color-ink-3)] line-clamp-3"}`}>{s.d}</div>
            </button>
          ))}
        </div>
      </Card>

      <Card className="col-span-4" title="Deployed right now · live inventory" icon={Server}>
        {!live ? <div className="h-32 rounded-xl shimmer" /> : <Inventory live={live} />}
      </Card>

      <Card className="col-span-12" title="Design principles · why it is built this way" icon={Database}>
        <div className="grid grid-cols-4 gap-4 text-[12px]">
          {[
            ["Deterministic where it matters", "Identity, consent, refund limits and PII handling are code with unit tests; models plan, reason and talk. Spoken numbers are computed, not generated."],
            ["One copy of the data", "Lakeflow builds gold once; Lakebase serves it to the agents in milliseconds; Genie and the dashboard read the same governed tables; Lakehouse Sync brings the agents' writes back."],
            ["Least privilege, declared", "Each app has its own service principal, schema and grants in the bundle; each agent sees only its tools, and the code refuses any other; models are reached through model services with policies."],
            ["Measured, then changed", "Every turn is traced; a daily job scores real conversations with calibrated judges; a benchmark drives routing; policies were probed before trusting them."],
          ].map(([t, d]) => <div key={t}><div className="font-semibold text-[var(--color-ink)] mb-1">{t}</div><div className="text-[var(--color-ink-2)] leading-relaxed">{d}</div></div>)}
        </div>
      </Card>
    </div>
  );
}

function Inventory({ live }: { live: any }) {
  const ok = (v: any) => v != null && !(typeof v === "object" && !Array.isArray(v) && v.error);
  const ms = Array.isArray(live.model_services) ? live.model_services : [];
  const tools: string[] = Array.isArray(live.mcp_tools) ? live.mcp_tools : [];
  const business = tools.filter((t) => /^(crm|bss|oss)_/.test(t));
  const st = ok(live.agent_state) ? live.agent_state : {};
  const rows: [string, string, boolean][] = [
    ["Model services (Unity AI Gateway)", ms.length ? `${ms.length} · ${ms.map((m: string) => m.split(".").pop()).join(", ")}` : "—", ms.length > 0],
    ["MCP tools discovered", tools.length ? `${business.length} business + ${tools.length - business.length} supervisor/RAG` : "—", tools.length > 0],
    ["AI Search index", ok(live.kb_index_rows) ? `${num(live.kb_index_rows)} chunks indexed` : "—", ok(live.kb_index_rows)],
    ["Lakebase serving", ok(live.lakebase) ? `${num(live.lakebase.customers)} customers · ${Number(live.lakebase.lakebase_ms).toFixed(1)} ms` : "—", ok(live.lakebase)],
    ["Agent state (Lakebase)", ok(live.agent_state) ? `${num(st.conversations)} conversations · ${num(st.agent_steps)} steps` : "—", ok(live.agent_state)],
  ];
  return (
    <div className="space-y-2">
      {rows.map(([k, v, good]) => (
        <div key={k} className="flex items-start gap-2 text-[12px]">
          <span className={`mt-1 w-2 h-2 rounded-full shrink-0 ${good ? "bg-[var(--color-ok)]" : "bg-[var(--color-warn)]"}`} aria-hidden />
          <div className="min-w-0"><div className="text-[var(--color-ink-2)]">{k} <span className="sr-only">{good ? "ok" : "unavailable"}</span></div><div className="text-[11.5px] text-[var(--color-ink)] break-words">{v}</div></div>
        </div>
      ))}
      <div className="text-[10.5px] text-[var(--color-ink-3)] pt-1">Also deployed by the bundle: catalog <b>{live.catalog}</b> (bronze · silver · gold · ai · ops · observability), Lakeflow pipeline, 3 jobs, Genie space, AI/BI dashboard, SQL alerts, 2 apps.</div>
    </div>
  );
}
