import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowRight, Bot, Boxes, Cpu, Database, FileSearch, GitBranch, Scale, ShieldCheck, Wrench } from "lucide-react";
import { getJSON } from "../lib/api";
import { AGENT_COLOR, shortModel } from "./Brain";
import { Card, Empty } from "./Insights";

const SPLIT_COLORS = ["var(--color-agent-orch)", "var(--color-agent-bill)", "var(--color-agent-tech)"];

export function FactoryView() {
  const [d, setD] = useState<any>();
  const [card, setCard] = useState<any>();
  const [err, setErr] = useState<string>();
  useEffect(() => { getJSON<any>("/api/factory").then(setD).catch((e) => setErr(String(e))); }, []);
  if (err) return <div className="p-8 text-[var(--color-crit)]">{err}</div>;
  if (!d) return <div className="p-8 grid grid-cols-3 gap-4">{Array.from({ length: 6 }).map((_, i) => <div key={i} className="h-48 rounded-2xl shimmer" />)}</div>;
  return (
    <div className="p-5 grid grid-cols-12 gap-4">
      <Journey />
      <Hero />
      <Card className="col-span-7" title="AI Model Registry · model services in Unity AI Gateway" icon={Cpu}>
        <div className="space-y-2.5">
          {d.model_services.map((m: any) => (
            <div key={m.name} className="rounded-xl border border-white/10 px-3 py-2.5">
              <div className="flex justify-between items-baseline"><b className="text-[13px]">{m.name}</b><span className="text-[10px] text-[var(--color-ink-3)]">{m.inference_table ? `inference table: ${String(m.inference_table).split(".").pop()}` : ""}</span></div>
              <div className="text-[11px] text-[var(--color-ink-3)] mb-1.5">{m.comment}</div>
              <div className="flex h-5 rounded-md overflow-hidden gap-[2px]" role="img" aria-label="Traffic split">
                {m.destinations.map((x: any, i: number) => <div key={x.model} className="h-5 text-[10px] font-semibold px-2 flex items-center whitespace-nowrap" style={{ width: `${x.pct ?? 100}%`, background: SPLIT_COLORS[i % 3] }}>{shortModel(x.model)} · {x.pct ?? 100}%</div>)}
              </div>
              <div className="flex flex-wrap gap-1.5 mt-1.5 text-[10.5px] text-[var(--color-ink-2)]">
                {m.fallbacks.length > 0 && <span className="px-1.5 py-0.5 rounded bg-white/5">fallback: {m.fallbacks.map(shortModel).join(" → ")}</span>}
                {m.rate_limits.map((r: any, i: number) => <span key={i} className="px-1.5 py-0.5 rounded bg-white/5">{String(r.key).replace("RATE_LIMIT_KEY_", "").toLowerCase()}: {r.requests ? `${r.requests} QPM` : `${(Number(r.tokens) / 1e6).toFixed(1)}M TPM`}</span>)}
              </div>
            </div>
          ))}
        </div>
      </Card>
      <Card className="col-span-5" title="Model selection policy by use case" icon={GitBranch}>
        <table className="w-full text-[11.5px]">
          <thead><tr className="text-[10px] uppercase text-[var(--color-ink-3)]"><th className="text-left py-1">Use case</th><th className="text-left">Priority</th><th className="text-right">SLO p95</th><th className="text-right">Max €/call</th></tr></thead>
          <tbody>{d.routing.map((r: any, i: number) => (
            <tr key={i} className="border-t border-white/5" title={r.rationale}><td className="py-1.5"><div className="text-[var(--color-ink)]">{r.use_case}</div><div className="text-[10px] text-[var(--color-ink-3)]">{r.model_service?.split(".").pop()} · {r.rationale}</div></td>
              <td>{r.priority}</td><td className="text-right tabular-nums">{Number(r.slo_p95_s).toFixed(1)} s</td><td className="text-right tabular-nums">{Number(r.max_eur_per_call).toFixed(3)}</td></tr>))}</tbody>
        </table>
      </Card>
      <Card className="col-span-7" title="AI Agent Registry · agent cards (A2A)" icon={Bot}>
        <div className="grid grid-cols-2 gap-3">
          {d.agents.map((a: any) => (
            <button key={a.agent_id} onClick={() => setCard(a)} className="text-left rounded-xl border border-white/10 hover:border-[var(--color-accent)] px-3 py-2.5 transition" style={{ borderTop: `3px solid ${AGENT_COLOR[a.agent_id] ?? "#8079b3"}` }}>
              <div className="flex justify-between"><b className="text-[13px]">{a.name}</b><span className={`text-[10px] px-1.5 rounded ${a.status === "production" ? "text-[var(--color-ok)]" : "text-[var(--color-warn)]"}`}>{a.status === "production" ? "✓" : "◐"} {a.status} · v{a.version}</span></div>
              <div className="text-[11px] text-[var(--color-ink-3)] line-clamp-2 mt-0.5">{a.description}</div>
              <div className="flex flex-wrap gap-1 mt-1.5">{(a.skills ?? []).slice(0, 4).map((x: string) => <span key={x} className="text-[10px] px-1.5 py-0.5 rounded bg-white/5">{x}</span>)}</div>
              <div className="text-[10.5px] text-[var(--color-ink-2)] mt-1.5">models: {a.planner_model_service?.split(".").pop()} → {a.specialist_model_service?.split(".").pop()}</div>
            </button>
          ))}
        </div>
      </Card>
      <Card className="col-span-5" title="Tool Registry · MCP (BSS · CRM · OSS on Lakebase) + AI Search" icon={Wrench} right={<span className="text-[10px] text-[var(--color-ok)]">✓ {d.mcp.discovered_tools.length} tools discovered live</span>}>
        <div className="scroll-thin overflow-auto max-h-[330px]">
          <table className="w-full text-[11.5px]">
            <tbody>{d.tools.map((t: any) => (
              <tr key={t.tool_name} className="border-t border-white/5" title={`${t.description} · ${t.data_source}`}>
                <td className="py-1.5"><span className="text-[10px] px-1.5 py-0.5 rounded bg-white/5 mr-1.5">{t.system}</span><span className="font-mono text-[11px]">{t.tool_name}</span></td>
                <td className="text-right whitespace-nowrap">{t.access === "write" ? <span className="text-[10px] text-[var(--color-serious)]">✎ write</span> : <span className="text-[10px] text-[var(--color-ink-3)]">read</span>}
                  {String(t.requires_consent) === "true" && <span className="ml-1 text-[10px] text-[var(--color-warn)]">· consent</span>}
                  {t.human_in_the_loop && t.human_in_the_loop !== "no" && <span className="ml-1 text-[10px] text-[var(--color-warn)]">· HITL {t.human_in_the_loop}</span>}</td>
              </tr>))}</tbody>
          </table>
        </div>
      </Card>
      <Card className="col-span-4" title="Knowledge · vector index registry" icon={FileSearch}>
        <div className="text-[12px] space-y-1.5">
          <div className="font-mono text-[11px]">{d.kb_index}</div>
          <div className="text-[var(--color-ink-2)]">Databricks AI Search · standard endpoint · Delta Sync from a Lakeflow streaming table (CDF) · managed embeddings <b>qwen3-embedding-0.6b</b> · <b>hybrid</b> search (vector + keyword).</div>
          <div className="text-[var(--color-ink-3)]">Sources: Smart Hub 6 support manual (PDF → ai_parse_document → section-aware chunks with page numbers) + internal agent KB. Governed in Unity Catalog.</div>
        </div>
      </Card>
      <Card className="col-span-4" title="Model benchmark (MLflow evaluate)" icon={Scale}>
        {d.benchmark?.length ? (
          <table className="w-full text-[11px]"><thead><tr className="text-[10px] uppercase text-[var(--color-ink-3)]"><th className="text-left">Model</th><th className="text-right">Quality</th><th className="text-right">p50</th><th className="text-right">€/call</th></tr></thead>
            <tbody>{d.benchmark.map((b: any, i: number) => <tr key={i} className="border-t border-white/5"><td className="py-1">{b.use_case}<div className="text-[10px] text-[var(--color-ink-3)]">{shortModel(b.model)}</div></td>
              <td className="text-right tabular-nums">{Number(b.quality_score).toFixed(2)}</td><td className="text-right tabular-nums">{(Number(b.p50_latency_ms) / 1000).toFixed(1)} s</td><td className="text-right tabular-nums">{Number(b.cost_eur_per_call).toFixed(4)}</td></tr>)}</tbody></table>
        ) : <Empty text="Run the benchmark job to populate viewo_care.ai.model_benchmark." />}
      </Card>
      <Card className="col-span-4" title="Asset lifecycle & governance" icon={ShieldCheck}>
        <ul className="text-[12px] space-y-1.5 text-[var(--color-ink-2)]">
          <li><Boxes size={12} className="inline mr-1" />Prompts versioned in Unity Catalog with a <i>production</i> alias.</li>
          <li><Database size={12} className="inline mr-1" />Agents registered as models in <b>Unity Catalog</b> (versions, lineage, permissions).</li>
          <li><ShieldCheck size={12} className="inline mr-1" />Guardrails as <b>service policies</b> on the model services (jailbreak, registered-agent check).</li>
          <li><Cpu size={12} className="inline mr-1" />OTEL traces in UC Delta tables · LLM-judge evaluation · human feedback.</li>
          <li><GitBranch size={12} className="inline mr-1" />Everything deployed as code with a <b>Declarative Automation Bundle</b>.</li>
        </ul>
      </Card>
      {card && createPortal(
        <div className="fixed inset-0 z-50 bg-black/70 grid place-items-center p-6" onClick={() => setCard(undefined)}>
          <div className="glass rounded-2xl p-5 max-w-3xl w-full max-h-[85vh] overflow-auto scroll-thin" onClick={(e) => e.stopPropagation()}>
            <div className="card-title mb-2">Agent Card (A2A) · {card.name}</div>
            <pre className="text-[11px] text-[var(--color-ink-2)] whitespace-pre-wrap">{JSON.stringify(card.agent_card ?? card, null, 2)}</pre>
          </div>
        </div>, document.body
      )}
    </div>
  );
}

/** End-to-end data journey: one governed path from raw files to the business app. */
function Journey() {
  const steps: [string, string][] = [
    ["Raw files", "CRM · billing · CDRs · OSS telemetry · PDFs"],
    ["Lakeflow", "bronze → silver → gold · expectations · AUTO CDC"],
    ["Unity Catalog", "governance · tags · masks · lineage"],
    ["Lakebase", "serving tables + agent state"],
    ["Agents", "LangGraph · MCP · Unity AI Gateway"],
    ["Genie", "natural-language analytics"],
    ["App", "voice care + console"],
  ];
  return (
    <div className="col-span-12 glass rounded-2xl px-4 py-3 flex items-center gap-1.5 overflow-x-auto scroll-thin" aria-label="Data journey">
      <div className="text-[12px] font-semibold pr-3 border-r border-white/10 whitespace-nowrap">Data journey</div>
      {steps.map(([t, sub], i) => (
        <div key={t} className="flex items-center gap-1.5">
          <div className="rounded-xl border border-white/10 px-2.5 py-1.5 min-w-[118px]" style={i === 3 ? { borderColor: "var(--color-accent)" } : undefined}>
            <div className="text-[12px] font-semibold">{t}</div><div className="text-[10px] text-[var(--color-ink-3)] leading-tight">{sub}</div>
          </div>
          {i < steps.length - 1 && <ArrowRight size={14} className="text-[var(--color-ink-3)] shrink-0" />}
        </div>
      ))}
    </div>
  );
}

function Hero() {
  const steps = [["1", "Build & evaluate models", "Benchmark + UC registration"], ["2", "AI Catalog", "Tools · vector index · models · agents"], ["3", "Orchestrator", "LangGraph · deterministic + agentic"],
    ["4", "Specialist agents", "Billing · Tech Support (pro-code)"], ["5", "AI integration", "MCP · A2A cards · RAG · AI Gateway"]];
  return (
    <div className="col-span-12 glass rounded-2xl p-4 flex items-center gap-3">
      <div className="text-[13px] font-semibold pr-3 border-r border-white/10">AI Factory</div>
      {steps.map(([n, t, sub]) => (
        <div key={n} className="flex-1 flex items-center gap-2">
          <span className="w-7 h-7 rounded-full bg-[var(--color-brand)] grid place-items-center text-[12px] font-bold">{n}</span>
          <div><div className="text-[12px] font-semibold">{t}</div><div className="text-[10.5px] text-[var(--color-ink-3)]">{sub}</div></div>
        </div>
      ))}
    </div>
  );
}
