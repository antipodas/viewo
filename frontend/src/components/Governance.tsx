import { useEffect, useState } from "react";
import { Activity, BarChart3, BadgeCheck, ChevronDown, ChevronRight, Database, ExternalLink, Loader2, MessageSquareText, Receipt, RefreshCw, Router, Send, ShieldCheck, Sparkles } from "lucide-react";
import { askGenie, eur, getJSON, num, type GenieAnswer } from "../lib/api";
import { AGENT_COLOR, AGENT_LABEL } from "./Brain";
import { Card, Empty } from "./Insights";

export function GovernanceView() {
  const [d, setD] = useState<any>();
  const [err, setErr] = useState<string>();
  const [loading, setLoading] = useState(false);
  const load = () => { setLoading(true); getJSON<any>("/api/observability").then((x) => { setD(x); setErr(undefined); }).catch((e) => setErr(String(e))).finally(() => setLoading(false)); };
  useEffect(load, []);
  if (err && !d) return <div className="p-8 text-[var(--color-crit)]">{err}</div>;
  if (!d) return <div className="p-8 grid grid-cols-4 gap-4">{Array.from({ length: 8 }).map((_, i) => <div key={i} className="h-28 rounded-2xl shimmer" />)}</div>;
  const k = d.kpis ?? {};
  const tiles: [string, string, string][] = [
    ["AI containment (30 d)", k.containment_pct != null ? `${k.containment_pct}%` : "—", "resolved end-to-end without a human"],
    ["AI interactions (30 d)", num(k.interactions), "pilot history + live calls"],
    ["AI cost / interaction", eur(k.cost_per_interaction_eur, 3), "LLM tokens, attributed per agent"],
    ["Human cost avoided (30 d)", eur(k.cost_avoided_eur, 0), "vs. fully loaded human contact"],
    ["AI cost (30 d)", eur(k.ai_cost_eur), "all agents, all channels"],
    ["Refunds issued by AI", eur(k.refunded_eur), "wrong charges credited automatically"],
    ["Truck rolls avoided", num(k.truck_rolls_avoided), "fixed remotely with consent"],
    ["CSAT", k.csat ?? "—", "1–5 · post-interaction"],
  ];
  const costs = d.cost_by_agent ?? [];
  const maxCost = Math.max(...costs.map((x: any) => Number(x.cost_eur)), 1);
  return (
    <div className="p-5 grid grid-cols-12 gap-4">
      <div className="col-span-12 flex items-center justify-between">
        <div><div className="text-[18px] font-semibold">AI Governance & Observability</div>
          <div className="text-[12px] text-[var(--color-ink-3)]">Business, technical and cost view · 45-day AI pilot (synthetic) + this demo's live traffic (Lakebase → Lakehouse Sync → Unity Catalog)</div></div>
        <div className="flex gap-2">
          {[["AI/BI dashboard", d.links?.dashboard, BarChart3], ["Genie agent", d.links?.genie, MessageSquareText], ["MLflow traces", d.links?.experiment, Activity], ["Unity AI Gateway", d.links?.gateway, ShieldCheck]].map(([l, u, I]: any) =>
            u ? <a key={l} href={u} target="_blank" rel="noreferrer" className="text-[12px] px-3 py-1.5 rounded-lg border border-white/15 hover:border-[var(--color-accent)] inline-flex items-center gap-1.5"><I size={13} />{l}<ExternalLink size={11} /></a> : null)}
          <button onClick={load} className="text-[12px] px-3 py-1.5 rounded-lg bg-[var(--color-brand)] inline-flex items-center gap-1.5"><RefreshCw size={13} className={loading ? "animate-spin" : ""} />Refresh</button>
        </div>
      </div>
      {tiles.map(([l, v, sub]) => (
        <div key={l} className="col-span-3 glass rounded-2xl p-4"><div className="card-title">{l}</div><div className="text-[28px] font-bold tabular-nums mt-1">{v}</div><div className="text-[11px] text-[var(--color-ink-3)]">{sub}</div></div>
      ))}
      <GeniePanel />
      <Card className="col-span-5" title="Cost by agent · 30 days (attribution)" icon={BarChart3}>
        {costs.length === 0 ? <Empty text="No cost data yet." /> : <div className="space-y-2">{costs.map((a: any) => (
          <div key={a.agent} className="flex items-center gap-2 text-[12px]">
            <span className="w-32 text-[var(--color-ink-2)]">{AGENT_LABEL[a.agent] ?? a.agent}</span>
            <div className="flex-1 h-3 rounded bg-white/5"><div className="h-3 rounded-r-[4px]" style={{ width: `${(Number(a.cost_eur) / maxCost) * 100}%`, background: AGENT_COLOR[a.agent] ?? "var(--color-ink-3)" }} /></div>
            <span className="w-20 text-right tabular-nums">{eur(a.cost_eur)}</span>
            <span className="w-24 text-right tabular-nums text-[var(--color-ink-3)]">p50 {num(Math.round(Number(a.p50_latency_ms)))} ms</span>
          </div>))}</div>}
      </Card>
      <Card className="col-span-7" title="Live conversations · state in Lakebase, traces in Unity Catalog" icon={Activity} right={d.lakebase_ms != null ? <span className="text-[10.5px] text-[var(--color-accent)] inline-flex items-center gap-1"><Database size={11} />served from Lakebase in {Number(d.lakebase_ms).toFixed(0)} ms</span> : null}>
        {!d.conversations?.length ? <Empty text="Make a call in the AI Runtime tab: it will appear here with its cost and traces." /> : (
          <table className="w-full text-[11.5px]"><thead><tr className="text-[10px] uppercase text-[var(--color-ink-3)]"><th className="text-left py-1">Conversation</th><th className="text-left">Intent</th><th className="text-left">Outcome</th><th className="text-right">Turns</th><th className="text-right">AI cost</th><th className="text-right">Refund</th><th /></tr></thead>
            <tbody>{d.conversations.map((x: any) => {
              const traces: string[] = Array.isArray(x.trace_ids) ? x.trace_ids : (() => { try { return JSON.parse(x.trace_ids ?? "[]"); } catch { return []; } })();
              const tid = String(traces[traces.length - 1] ?? "").split("/").pop();
              return <tr key={x.conversation_id} className="border-t border-white/5"><td className="py-1.5 font-mono text-[10.5px]">{x.conversation_id}<div className="text-[10px] text-[var(--color-ink-3)] font-sans">{String(x.started_at ?? "").slice(0, 19).replace("T", " ")}</div></td>
                <td>{x.primary_intent ?? "—"}</td><td className={x.resolution === "contained" ? "text-[var(--color-ok)]" : "text-[var(--color-ink-2)]"}>{x.resolution === "contained" ? "✓ contained by AI" : x.resolution}{x.truck_roll_avoided ? " · truck roll avoided" : ""}</td>
                <td className="text-right">{x.turns}</td><td className="text-right tabular-nums">€{Number(x.ai_cost_eur ?? 0).toFixed(3)}</td><td className="text-right tabular-nums">{eur(x.refunded_eur)}</td>
                <td className="text-right">{tid && d.links?.experiment && <a className="text-[var(--color-accent)]" target="_blank" rel="noreferrer" href={`${d.links.experiment.replace(/\/traces$/, "")}/traces/${tid}`}>trace ↗</a>}</td></tr>;
            })}</tbody></table>
        )}
      </Card>
      <Card className="col-span-6" title="Claims registered by agents (BSS)" icon={Receipt}>
        <List rows={d.claims ?? []} render={(c: any) => <><b>{c.claim_id}</b> · {eur(c.amount_eur)} · <span className={String(c.status).startsWith("approved") ? "text-[var(--color-ok)]" : "text-[var(--color-warn)]"}>{String(c.status).replaceAll("_", " ")}</span><div className="text-[10.5px] text-[var(--color-ink-3)]">{c.customer_id} · {c.invoice_id} · {c.created_by_agent} · {String(c.created_at ?? "").slice(0, 19).replace("T", " ")}</div></>} />
      </Card>
      <Card className="col-span-6" title="Technical tickets & remote actions (OSS)" icon={Router}>
        <List rows={d.tickets ?? []} render={(t: any) => <><b>{t.ticket_id}</b> · {t.category} · <span className={t.status === "resolved" ? "text-[var(--color-ok)]" : "text-[var(--color-warn)]"}>{t.status}</span><div className="text-[10.5px] text-[var(--color-ink-3)]">{t.customer_id} · {t.created_by_agent} · {String(t.created_at ?? "").slice(0, 19).replace("T", " ")}</div></>} />
      </Card>
    </div>
  );
}

const SUGGESTED = [
  "How much do we owe customers because of the legacy rating code, by region?",
  "What is the AI containment rate by intent over the last 30 days?",
  "How many routers are affected by KI-2026-117 and where?",
];

/** Natural-language analytics with the Genie agent (Conversation API via the app backend). */
function GeniePanel() {
  const [q, setQ] = useState("");
  const [conv, setConv] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<{ q: string; a: GenieAnswer }[]>([]);
  const [showSql, setShowSql] = useState<Record<number, boolean>>({});
  const ask = async (question: string) => {
    if (!question.trim() || busy) return;
    setBusy(true); setQ("");
    const a = await askGenie(question, conv);
    if (a.conversation_id) setConv(a.conversation_id);
    setHistory((h) => [...h, { q: question, a }]);
    setBusy(false);
  };
  return (
    <Card className="col-span-12" title="Ask Genie · Care & Revenue Assurance agent" icon={Sparkles}
      right={conv ? <button className="text-[10.5px] text-[var(--color-ink-3)] hover:text-white" onClick={() => { setConv(undefined); setHistory([]); }}>New conversation</button> : <span className="text-[10.5px] text-[var(--color-ink-3)]">natural language → governed SQL on Unity Catalog</span>}>
      <div className="flex flex-wrap gap-1.5 mb-3">
        {SUGGESTED.map((s) => <button key={s} disabled={busy} onClick={() => ask(s)} className="text-[11px] px-2.5 py-1 rounded-full border border-white/15 hover:border-[var(--color-accent)] text-[var(--color-ink-2)] disabled:opacity-40">{s}</button>)}
      </div>
      <div className="space-y-3 max-h-[420px] overflow-auto scroll-thin pr-1">
        {history.map((h, i) => (
          <div key={i} className="fade-up">
            <div className="text-[12px] text-[var(--color-ink)] font-semibold mb-1">› {h.q}</div>
            {h.a.error ? <div className="text-[12px] text-[var(--color-crit)]">✕ {h.a.error}</div> : <>
              {h.a.text && <div className="text-[12px] text-[var(--color-ink-2)] whitespace-pre-wrap">{h.a.text}</div>}
              {h.a.description && <div className="text-[11px] text-[var(--color-ink-3)] mt-0.5">{h.a.description}</div>}
              {h.a.rows?.length > 0 && <div className="mt-2 overflow-auto scroll-thin max-h-[220px] rounded-lg border border-white/10">
                <table className="w-full text-[11px]"><thead className="sticky top-0 bg-[var(--color-navy-850)]"><tr>{h.a.columns.map((c) => <th key={c} className="text-left px-2 py-1 text-[10px] uppercase text-[var(--color-ink-3)] font-semibold">{c}</th>)}</tr></thead>
                  <tbody>{h.a.rows.map((r, j) => <tr key={j} className="border-t border-white/5">{r.map((v, m) => <td key={m} className={`px-2 py-1 ${isNaN(Number(v)) ? "" : "text-right tabular-nums"}`}>{v == null ? "—" : String(v)}</td>)}</tr>)}</tbody></table></div>}
              {h.a.sql && <div className="mt-1.5">
                <button className="text-[10.5px] text-[var(--color-accent)] inline-flex items-center gap-1" onClick={() => setShowSql((x) => ({ ...x, [i]: !x[i] }))}>{showSql[i] ? <ChevronDown size={12} /> : <ChevronRight size={12} />}Generated SQL (auditable)</button>
                {showSql[i] && <pre className="mt-1 text-[10.5px] text-[var(--color-ink-2)] bg-black/30 rounded-lg p-2 whitespace-pre-wrap">{h.a.sql}</pre>}
              </div>}
              {!h.a.text && !h.a.rows?.length && !h.a.sql && <div className="text-[12px] text-[var(--color-ink-3)]">Genie returned no answer for this question.</div>}
            </>}
          </div>
        ))}
        {busy && <div className="text-[12px] text-[var(--color-ink-3)] inline-flex items-center gap-2"><Loader2 size={14} className="animate-spin" />Genie is writing and running the SQL… (usually 10–20 s)</div>}
        {history.length === 0 && !busy && <Empty text="Ask about refunds owed, containment, truck rolls avoided or the KI-2026-117 blast radius. Follow-up questions keep the conversation context." />}
      </div>
      <form className="mt-3 flex items-center gap-2 bg-white/5 rounded-xl px-3 py-2" onSubmit={(e) => { e.preventDefault(); void ask(q); }}>
        <input value={q} onChange={(e) => setQ(e.target.value)} disabled={busy} placeholder={conv ? "Ask a follow-up…" : "Ask a question about care, billing or the network…"} className="flex-1 bg-transparent outline-none text-[12.5px] placeholder:text-[var(--color-ink-3)]" />
        <button disabled={busy || !q.trim()} aria-label="Ask Genie" className="text-[var(--color-accent)] disabled:opacity-30"><Send size={15} /></button>
      </form>
    </Card>
  );
}

const List = ({ rows, render }: any) => rows.length === 0 ? <Empty text="No records yet." /> : (
  <ul className="space-y-1.5 text-[12px]">{rows.map((r: any, i: number) => <li key={i} className="flex gap-2"><BadgeCheck size={14} className="text-[var(--color-ok)] shrink-0 mt-0.5" /><div>{render(r)}</div></li>)}</ul>
);
