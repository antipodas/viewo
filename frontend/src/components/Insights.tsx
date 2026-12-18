import { CheckCircle2, Coins, Database, Gauge, HeartPulse, Lock, ShieldAlert, ShieldCheck, UserCheck, Users } from "lucide-react";
import { eur } from "../lib/api";
import type { ConvState } from "../lib/useConversation";
import { AGENT_COLOR, AGENT_LABEL } from "./Brain";

export const Card = ({ title, icon: Icon, children, right, className = "" }: any) => (
  <section className={`glass rounded-2xl p-4 ${className}`}>
    <div className="flex items-center justify-between mb-3">
      <div className="flex items-center gap-2 card-title">{Icon && <Icon size={14} className="text-[var(--color-accent)]" />}{title}</div>{right}
    </div>
    {children}
  </section>
);

const SENT: Record<string, { label: string; color: string }> = {
  very_negative: { label: "Very negative", color: "var(--color-crit)" }, negative: { label: "Negative", color: "var(--color-serious)" },
  neutral: { label: "Neutral", color: "var(--color-ink-2)" }, positive: { label: "Positive", color: "var(--color-ok)" },
};

export function PerceptionCard({ s }: { s: ConvState }) {
  const p = s.perception;
  const sent = p?.sentiment;
  const score = Number(sent?.score ?? 0);
  return (
    <Card title="Intent & sentiment" icon={HeartPulse} right={p?.language ? <span className="text-[10px] text-[var(--color-ink-3)]">language: {p.language}</span> : null}>
      {!p ? <Empty text="Waiting for the customer's first sentence…" /> : <>
        <div className="flex flex-wrap gap-1.5 mb-3">
          {p.intents?.map((it: any, i: number) => (
            <span key={i} title={it.summary} className="text-[11px] px-2 py-1 rounded-lg border" style={{ borderColor: it.domain ? AGENT_COLOR[it.domain === "billing" ? "billing" : "tech"] : "rgba(160,150,240,.3)" }}>
              <b className="text-[var(--color-ink)]">{it.intent}</b>{it.domain && <span className="text-[var(--color-ink-3)]"> · {it.domain}</span>}
            </span>
          ))}
        </div>
        <div className="flex items-center gap-3">
          <div className="flex-1">
            <div className="h-2 rounded-full bg-gradient-to-r from-[#d03b3b] via-[#4f4a7a] to-[#0ca30c] relative">
              <span className="absolute -top-1 w-4 h-4 rounded-full bg-white ring-2 ring-[var(--color-navy-900)] transition-all" style={{ left: `calc(${((score + 1) / 2) * 100}% - 8px)` }} />
            </div>
            <div className="flex justify-between text-[10px] text-[var(--color-ink-3)] mt-1"><span>negative</span><span>neutral</span><span>positive</span></div>
          </div>
          <div className="text-right">
            <div className="text-sm font-semibold" style={{ color: SENT[sent?.label]?.color }}>{SENT[sent?.label]?.label ?? sent?.label}</div>
            <div className="text-[11px] text-[var(--color-ink-3)]">{sent?.emotion}</div>
          </div>
        </div>
        {p.pin_detected && <div className="mt-2 text-[10.5px] text-[var(--color-ink-3)]"><Lock size={11} className="inline mr-1" />Security PIN detected → handed to the deterministic verification step (hash comparison; never stored or shown).</div>}
      </>}
    </Card>
  );
}

export function CustomerCard({ s }: { s: ConvState }) {
  const c = s.customer;
  return (
    <Card title="Customer 360" icon={Users} right={<AuthBadge status={s.auth} />}>
      {!c ? <Empty text={s.auth === "pin_requested" ? "Identified by DNI (hash lookup in CRM). Waiting for security-PIN verification — deterministic flow, no LLM decides."
        : s.auth === "id_requested" || s.auth === "id_not_found" ? "Caller unknown: the assistant asks for the DNI first and uses no name until it matches." : "Not identified yet"} /> : (
        <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-[12px]">
          <Field k="Customer" v={c.full_name} big />
          <Field k="Segment" v={`${c.segment} · ${c.value_tier}`} />
          <Field k="Tenure" v={c.tenure_months != null ? `${Math.round(Number(c.tenure_months) / 12)} years` : undefined} />
          <Field k="Plan" v={c.plan_name ?? c.plan_id} />
          <Field k="Lines" v={c.lines != null ? `${c.lines} (fixed + mobile)` : undefined} />
          <Field k="Last NPS" v={c.nps_last} />
          <Field k="Churn risk (model)" v={c.churn_risk != null ? `${Math.round(Number(c.churn_risk) * 100)}% · ${c.churn_risk_band} · v${c.churn_model_version}` : undefined} />
          <Field k="Router" v={c.router_serial ? `${c.router_model ?? ""} · ${c.router_serial}` : undefined} />
          <Field k="Payment" v={`${c.bank_name ?? ""} ${c.iban_masked ?? ""}`} big />
        </div>
      )}
    </Card>
  );
}

function AuthBadge({ status }: { status?: string }) {
  if (status === "verified") return <span className="text-[11px] inline-flex items-center gap-1 text-[var(--color-ok)]"><UserCheck size={13} /> Verified (DNI + PIN)</span>;
  if (status === "failed") return <span className="text-[11px] inline-flex items-center gap-1 text-[var(--color-crit)]"><ShieldAlert size={13} /> PIN mismatch</span>;
  if (status === "id_requested") return <span className="text-[11px] inline-flex items-center gap-1 text-[var(--color-warn)]"><Lock size={13} /> DNI pending</span>;
  if (status === "id_not_found") return <span className="text-[11px] inline-flex items-center gap-1 text-[var(--color-crit)]"><ShieldAlert size={13} /> DNI not found</span>;
  if (status === "pin_requested") return <span className="text-[11px] inline-flex items-center gap-1 text-[var(--color-warn)]"><Lock size={13} /> PIN pending</span>;
  return null;
}

export function CostCard({ s }: { s: ConvState }) {
  const byAgent: Record<string, number> = {};
  s.steps.forEach((x) => { byAgent[x.agent] = (byAgent[x.agent] ?? 0) + x.cost_eur; });
  const total = s.session?.cost_eur ?? Object.values(byAgent).reduce((a, b) => a + b, 0);
  const human = 4.8;
  const max = Math.max(...Object.values(byAgent), 0.0001);
  return (
    <Card title="Cost & performance (live)" icon={Coins}>
      <div className="flex items-end justify-between">
        <div>
          <div className="text-[28px] font-bold tabular-nums leading-none">€{total ? total.toFixed(3) : "0.000"}</div>
          <div className="text-[11px] text-[var(--color-ink-3)] mt-1">AI cost of this conversation · vs ~{eur(human)} for a human-handled call</div>
        </div>
        <div className="text-right text-[11px] text-[var(--color-ink-2)] tabular-nums space-y-0.5">
          <div><Gauge size={11} className="inline mr-1" />{s.turn?.latency_ms ? `${(s.turn.latency_ms / 1000).toFixed(1)} s turn` : "—"}</div>
          <div>{(s.session?.tokens ?? 0).toLocaleString("en-IE")} tokens</div>
          <div>{s.steps.length} steps</div>
        </div>
      </div>
      <div className="mt-3 space-y-1.5">
        {Object.entries(byAgent).map(([a, v]) => (
          <div key={a} className="flex items-center gap-2 text-[11px]">
            <span className="w-28 text-[var(--color-ink-2)]">{AGENT_LABEL[a] ?? a}</span>
            <div className="flex-1 h-2 rounded bg-white/5"><div className="h-2 rounded-r-[4px]" style={{ width: `${(v / max) * 100}%`, background: AGENT_COLOR[a] }} /></div>
            <span className="w-16 text-right tabular-nums text-[var(--color-ink-2)]">€{v.toFixed(4)}</span>
          </div>
        ))}
      </div>
      {s.session?.refunded_eur ? <div className="mt-3 text-[11px] text-[var(--color-ok)] flex items-center gap-1"><CheckCircle2 size={13} /> Refund credited to the customer: {eur(s.session.refunded_eur)}</div> : null}
    </Card>
  );
}

/** Proof point: every CRM/BSS/OSS lookup the agents make is served from Lakebase (synced tables), in milliseconds. */
export function LakebaseCard({ s }: { s: ConvState }) {
  const hits = s.lakebase;
  const sorted = hits.map((h) => h.ms).sort((a, b) => a - b);
  const p50 = sorted.length ? sorted[Math.floor((sorted.length - 1) / 2)] : undefined;
  const maxMs = Math.max(...sorted, 1);
  return (
    <Card title="Operational serving · Lakebase" icon={Database} right={p50 != null ? <span className="text-[11px] text-[var(--color-accent)] tabular-nums">p50 {p50.toFixed(0)} ms · {hits.length} lookups</span> : null}>
      {hits.length === 0 ? <Empty text="Every CRM / BSS / OSS lookup is served from Lakebase synced tables (UC gold → Postgres). Latencies appear here live." /> : (
        <ul className="space-y-1">
          {[...hits].reverse().slice(0, 6).map((h, i) => (
            <li key={i} className="flex items-center gap-2 text-[11px]">
              <span className="w-44 truncate font-mono text-[10.5px] text-[var(--color-ink-2)]">{h.tool}</span>
              <div className="flex-1 h-1.5 rounded bg-white/5"><div className="h-1.5 rounded-r-[4px] bg-[var(--color-accent)]" style={{ width: `${(h.ms / maxMs) * 100}%` }} /></div>
              <span className="w-28 text-right tabular-nums text-[var(--color-ink-2)]">served in {h.ms.toFixed(0)} ms</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function GuardrailsCard({ s }: { s: ConvState }) {
  const items = [...s.guardrails].reverse().slice(0, 6);
  return (
    <Card title="Guardrails & policies" icon={ShieldCheck}>
      <div className="grid grid-cols-3 gap-1.5 mb-3 text-[10px] text-center">
        {["Unity AI Gateway · service policies", "Agent · deterministic rules", "Unity Catalog · grants, tags & masks"].map((l) =>
          <div key={l} className="rounded-lg border border-white/10 px-1.5 py-1.5 text-[var(--color-ink-2)]">{l}</div>)}
      </div>
      {items.length === 0 ? <Empty text="No guardrail events yet." /> : (
        <ul className="space-y-1.5">
          {items.map((g, i) => (
            <li key={i} className="text-[11.5px] flex items-start gap-2 fade-up">
              <Decision d={g.decision} />
              <div><div className="text-[var(--color-ink)]">{g.layer}</div>
                <div className="text-[var(--color-ink-3)] break-all">{Object.entries(g.detail ?? {}).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : String(v)}`).join(" · ").slice(0, 260)}</div></div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Decision({ d }: { d: string }) {
  const m: Record<string, [string, string]> = { ALLOW: ["var(--color-ok)", "✓ ALLOW"], DENY: ["var(--color-crit)", "✕ DENY"], REDACT: ["var(--color-warn)", "▒ REDACT"], HOLD: ["var(--color-serious)", "⏸ HOLD"] };
  const [c, l] = m[d] ?? ["var(--color-ink-2)", d];
  return <span className="shrink-0 text-[10px] font-bold px-1.5 py-0.5 rounded border" style={{ color: c, borderColor: c }}>{l}</span>;
}

export const Field = ({ k, v, big }: any) => (
  <div className={big ? "col-span-2" : ""}><div className="text-[10px] uppercase tracking-wider text-[var(--color-ink-3)]">{k}</div>
    <div className={`${big ? "text-[15px] font-semibold" : ""} text-[var(--color-ink)]`}>{v ?? "—"}</div></div>
);
export const Empty = ({ text }: { text: string }) => <div className="text-[12px] text-[var(--color-ink-3)] py-2">{text}</div>;
