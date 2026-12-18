import { useState } from "react";
import { createPortal } from "react-dom";
import { AlertTriangle, BadgeCheck, BookOpen, FileText, GitBranch, Receipt, RotateCcw, Router, Wifi, X } from "lucide-react";
import { eur } from "../lib/api";
import type { ConvState } from "../lib/useConversation";
import { AGENT_COLOR, shortModel } from "./Brain";
import { Card, Empty } from "./Insights";

const CAT: Record<string, { label: string; tone: string }> = {
  price_change: { label: "Notified price change", tone: "var(--color-ink-2)" },
  legitimate_usage: { label: "Legitimate usage", tone: "var(--color-ink-2)" },
  wrong_charge: { label: "Wrong charge", tone: "var(--color-crit)" },
  promotion: { label: "Promotion", tone: "var(--color-ink-2)" },
  other: { label: "Other", tone: "var(--color-ink-2)" },
};
const signed = (v: number) => (v >= 0 ? "+" : "") + eur(v);

export function InvoiceCard({ s }: { s: ConvState }) {
  const a = s.invoice;
  const [pdf, setPdf] = useState(false);
  if (!a) return <Card title="Billing Agent · bill analysis" icon={Receipt}><Empty text="The Billing Agent will show the bill comparison and any wrong charges here." /></Card>;
  const prev = Number(a.previous.total_eur), cur = Number(a.latest.total_eur);
  const diffs: any[] = a.differences ?? [];
  const delta = cur - prev;
  // waterfall: previous total + each difference = latest total (one axis, zoomed to the delta region)
  const span = Math.max(Math.abs(delta), 0.5);
  const lo = Math.min(prev, cur) - span * 0.6, hi = Math.max(prev, cur) + span * 0.35;
  const X = (v: number) => ((v - lo) / (hi - lo)) * 100;
  let acc = prev;
  return (
    <Card title="Billing Agent · bill analysis" icon={Receipt} right={<span className="text-[10px] text-[var(--color-ink-3)]">via {shortModel(s.activeModels.billing)}</span>}>
      <div className="flex items-end justify-between mb-3">
        <div>
          <div className="text-[11px] text-[var(--color-ink-3)]">{a.previous.invoice_id} ({a.previous.billing_period}) → {a.latest.invoice_id} ({a.latest.billing_period})</div>
          <div className="text-[22px] font-bold tabular-nums">{eur(prev)} <span className="text-[var(--color-ink-3)]">→</span> {eur(cur)}</div>
        </div>
        <div className="text-right"><div className="text-[11px] text-[var(--color-ink-3)]">difference</div><div className="text-[20px] font-bold tabular-nums text-[var(--color-serious)]">{signed(delta)}</div></div>
      </div>
      <div className="space-y-1.5 mb-3" role="img" aria-label="Waterfall of the difference between bills">
        <Bar label={`Bill ${a.previous.billing_period}`} from={lo} to={prev} X={X} color="rgba(57,135,229,.55)" value={eur(prev)} />
        {diffs.map((d, i) => {
          const from = acc; acc += Number(d.amount_eur_inc_vat);
          const bad = d.category === "wrong_charge";
          return <Bar key={i} label={d.concept} from={from} to={acc} X={X} color={bad ? "var(--color-crit)" : "rgba(185,179,230,.55)"} value={signed(Number(d.amount_eur_inc_vat))} bad={bad} />;
        })}
        <Bar label={`Bill ${a.latest.billing_period}`} from={lo} to={cur} X={X} color="var(--color-agent-orch)" value={eur(cur)} />
      </div>
      <ul className="space-y-2">
        {diffs.map((d, i) => (
          <li key={i} className="text-[12px] rounded-xl border border-white/8 px-3 py-2 bg-white/[0.02]">
            <div className="flex justify-between gap-2">
              <span className="font-semibold text-[var(--color-ink)]">{d.category === "wrong_charge" && <AlertTriangle size={13} className="inline mr-1 text-[var(--color-crit)]" />}{d.concept}</span>
              <span className="tabular-nums">{signed(Number(d.amount_eur_inc_vat))}</span>
            </div>
            <div className="text-[11px] mt-0.5" style={{ color: CAT[d.category]?.tone }}>{CAT[d.category]?.label ?? d.category} · {d.legitimate ? "legitimate" : "to be refunded"}{d.section ? ` · ${d.section}` : ""}</div>
            <div className="text-[11px] text-[var(--color-ink-3)] mt-0.5">{d.explanation}</div>
          </li>
        ))}
      </ul>
      {a.claims?.map((c: any) => (
        <div key={c.claim_id} className="mt-3 rounded-xl px-3 py-2 border border-[var(--color-ok)]/50 bg-[var(--color-ok)]/10 text-[12px] flex items-center gap-2 fade-up">
          <BadgeCheck size={16} className="text-[var(--color-ok)]" />
          <div><b>Claim {c.claim_id}</b> · {eur(c.amount_eur)} · {String(c.status ?? "").replaceAll("_", " ")}<div className="text-[11px] text-[var(--color-ink-2)]">{c.refund_channel ?? "pending approval"} · registered in the BSS by the Billing Agent (MCP → Lakebase)</div></div>
        </div>
      ))}
      {!!a.data_quality_alerts?.length && (
        <div className="mt-3 text-[11px] text-[var(--color-warn)]">
          <div className="font-semibold mb-1 flex items-center gap-1"><AlertTriangle size={12} /> Data quality issues spotted by the AI</div>
          <ul className="list-disc pl-4 text-[var(--color-ink-2)] space-y-0.5">{a.data_quality_alerts.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
        </div>
      )}
      {!!a.highlights?.length && <button onClick={() => setPdf(true)} className="mt-3 w-full text-[12px] py-2 rounded-xl bg-[var(--color-brand)] hover:brightness-110 font-semibold flex items-center justify-center gap-2"><FileText size={14} /> Show the evidence on the original bill (ai_extract · citations)</button>}
      {pdf && <PdfModal invoice={a.latest} highlights={a.highlights} onClose={() => setPdf(false)} />}
    </Card>
  );
}

function Bar({ label, from, to, X, color, value, bad }: any) {
  const l = X(Math.min(from, to)), w = Math.max(X(Math.max(from, to)) - l, 0.8);
  return (
    <div className="flex items-center gap-2 text-[11px] group" title={`${label}: ${value}`}>
      <span className="w-40 truncate text-[var(--color-ink-2)]">{label}</span>
      <div className="flex-1 h-4 relative rounded bg-white/[0.03]">
        <div className="absolute top-0 h-4 rounded-[4px] transition-all" style={{ left: `${l}%`, width: `${w}%`, background: color, boxShadow: bad ? "0 0 12px rgba(208,59,59,.6)" : undefined }} />
      </div>
      <span className={`w-16 text-right tabular-nums ${bad ? "text-[var(--color-crit)] font-semibold" : "text-[var(--color-ink-2)]"}`}>{value}</span>
    </div>
  );
}

/** Rendered bill pages (ai_parse_document imageOutputPath, streamed from the UC volume) with ai_extract citation boxes. */
function PdfModal({ invoice, highlights, onClose }: { invoice: any; highlights: any[]; onClose: () => void }) {
  const pages = Array.from(new Set(highlights.map((h) => h.image_uri).filter(Boolean))) as string[];
  return createPortal(
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm grid place-items-center p-6" onClick={onClose}>
      <div className="glass rounded-2xl p-4 max-w-[1100px] w-full max-h-[92vh] overflow-auto scroll-thin" onClick={(e) => e.stopPropagation()}>
        <div className="flex justify-between items-center mb-3">
          <div><div className="card-title">Traceable evidence · ai_parse_document + ai_extract (citations with bounding boxes)</div>
            <div className="text-sm text-[var(--color-ink-2)]">Bill {invoice?.invoice_id} · period {invoice?.billing_period} · original PDF, page images served from Unity Catalog</div></div>
          <button onClick={onClose} aria-label="Close"><X /></button>
        </div>
        <div className={`grid gap-4 ${pages.length > 1 ? "grid-cols-2" : "grid-cols-1 max-w-[620px] mx-auto"}`}>
          {pages.map((uri) => <Page key={uri} uri={uri} boxes={highlights.filter((h) => h.image_uri === uri)} />)}
        </div>
        {pages.length === 0 && <Empty text="No page images available for this bill." />}
      </div>
    </div>, document.body
  );
}

function Page({ uri, boxes }: { uri: string; boxes: any[] }) {
  const [dim, setDim] = useState<{ w: number; h: number }>();
  const [err, setErr] = useState(false);
  return (
    <div className="relative rounded-lg overflow-hidden bg-white min-h-[200px]">
      {!dim && !err && <div className="absolute inset-0 shimmer" />}
      {err ? <div className="p-6 text-[12px] text-[#14142b]">Could not load the page image.</div> :
        <img src={`/api/document-page?path=${encodeURIComponent(uri)}`} className="w-full block" alt="Bill page"
          onLoad={(e) => setDim({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })} onError={() => setErr(true)} />}
      {dim && boxes.map((h, i) => {
        const [x0, y0, x1, y1] = h.coord ?? [0, 0, 0, 0];
        return <div key={i} className="absolute border-[3px] border-[#d03b3b] bg-[#d03b3b]/15 rounded fade-up" style={{ left: `${(x0 / dim.w) * 100}%`, top: `${(y0 / dim.h) * 100}%`, width: `${((x1 - x0) / dim.w) * 100}%`, height: `${((y1 - y0) / dim.h) * 100}%` }}>
          <span className="absolute -top-6 left-0 text-[11px] font-bold bg-[#d03b3b] text-white px-2 py-0.5 rounded whitespace-nowrap">{h.label}</span>
        </div>;
      })}
    </div>
  );
}

export function RouterCard({ s }: { s: ConvState }) {
  const r = s.router;
  if (!r) return <Card title="Tech Support Agent · diagnosis" icon={Router}><Empty text="The Technical Support Agent will show OSS telemetry, the RAG diagnosis and the remote action here." /></Card>;
  const restored = s.remote?.wifi_restored;
  const st = restored ? s.remote.router_after : r.router;
  const d = r.diagnosis ?? {};
  const ra = d.recommended_action ?? {};
  const mass = r.incidents?.mass_outage ?? d.mass_outage;
  return (
    <Card title="Tech Support Agent · diagnosis" icon={Router} right={<span className="text-[10px] text-[var(--color-ink-3)]">{r.router.model} · fw {r.router.firmware_version}</span>}>
      <div className="flex gap-3 mb-3">
        <Led label="Power" v={st?.power_led} /><Led label="Fibre" v={st?.fibre_led} /><Led label="WiFi" v={st?.wifi_led} />
        <div className="ml-auto text-right text-[11px] text-[var(--color-ink-2)]">
          <div>{st?.wifi_clients ?? 0} WiFi devices connected</div>
          <div className="text-[var(--color-ink-3)]">last event: {st?.last_event ?? "—"}</div>
        </div>
      </div>
      <Telemetry events={r.router.events_48h} restored={restored} />
      <div className="mt-3 text-[12px] space-y-1.5">
        <div><span className="text-[var(--color-ink-3)]">Diagnosis · </span>{d.diagnosis}</div>
        <div><span className="text-[var(--color-ink-3)]">Root cause · </span>{d.root_cause}</div>
        {d.since && <div><span className="text-[var(--color-ink-3)]">Since · </span>{d.since}</div>}
        <div className="flex flex-wrap gap-1.5 pt-1">
          {r.known_issues?.map((k: any) => <span key={k.known_issue_id} className="text-[10.5px] px-2 py-0.5 rounded-md border border-[var(--color-warn)]/60 text-[var(--color-warn)]">⚠ {k.known_issue_id} · remote fix success {Math.round(Number(k.remote_fix_success_rate) * 100)}%</span>)}
          {r.routers_currently_affected != null && <span className="text-[10.5px] px-2 py-0.5 rounded-md border border-white/15 text-[var(--color-ink-2)]">{r.routers_currently_affected} routers affected right now</span>}
          <span className="text-[10.5px] px-2 py-0.5 rounded-md border border-white/15 text-[var(--color-ink-2)]">{mass ? "⚠ Area outage" : `✓ No area outage${r.incidents?.area ? ` in ${r.incidents.area}` : ""}`}</span>
        </div>
        <div className="flex flex-wrap gap-1.5 pt-1">
          {r.kb?.slice(0, 4).map((k: any) => <span key={k.chunk_id} className="text-[10.5px] px-2 py-0.5 rounded-md bg-white/5 text-[var(--color-ink-2)] inline-flex items-center gap-1" title={k.chunk_id}><BookOpen size={11} />{k.section}{k.page ? ` · p.${k.page}` : ""}</span>)}
        </div>
      </div>
      <div className={`mt-3 rounded-xl px-3 py-2 text-[12px] border flex items-center gap-2 ${restored ? "border-[var(--color-ok)]/50 bg-[var(--color-ok)]/10" : "border-[var(--color-accent)]/40 bg-[var(--color-accent)]/10"}`}>
        {restored ? <Wifi size={16} className="text-[var(--color-ok)]" /> : <RotateCcw size={16} className="text-[var(--color-accent)]" />}
        {restored ? <div><b>WiFi restored</b> · remote reboot {s.remote.reboot?.action_id} · ticket {s.remote.ticket?.ticket_id} {s.remote.ticket?.status}</div>
          : <div><b>Recommended action:</b> {String(ra.type ?? "").replaceAll("_", " ")}{ra.success_rate ? ` (${Math.round(Number(ra.success_rate) * (Number(ra.success_rate) <= 1 ? 100 : 1))}% success)` : ""}{ra.requires_consent ? " · awaiting customer consent" : ""}</div>}
      </div>
    </Card>
  );
}

function Led({ label, v }: { label: string; v?: string }) {
  const ok = v === "green"; const off = v === "off";
  return <div className="flex flex-col items-center gap-1" title={`${label}: ${v ?? "unknown"}`}>
    <span className={`w-4 h-4 rounded-full ${ok ? "bg-[#0ca30c] shadow-[0_0_12px_#0ca30c]" : off ? "bg-[#2a2550] ring-1 ring-[var(--color-crit)]" : "bg-[#fab219]"}`} />
    <span className="text-[10px] text-[var(--color-ink-3)]">{label} · {ok ? "on" : off ? "off" : v ?? "?"}</span>
  </div>;
}

function Telemetry({ events, restored }: { events: any[]; restored?: boolean }) {
  const ev = [...(events ?? [])].sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
  const pts = ev.map((t: any) => Number(t.wifi_clients ?? 0));
  const W = 520, H = 70, max = Math.max(...pts, 12);
  const x = (i: number) => (i / Math.max(pts.length - 1, 1)) * W;
  const y = (v: number) => H - 6 - (v / max) * (H - 14);
  const path = pts.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  const fail = ev.findIndex((t: any) => t.wifi_led === "off");
  const back = restored ? ev.findIndex((t: any, i: number) => i > fail && t.wifi_led === "green") : -1;
  const fe = fail >= 0 ? ev[fail] : undefined;
  const time = fe ? String(fe.ts).slice(11, 16) : "";
  return (
    <div>
      <div className="flex justify-between text-[10px] text-[var(--color-ink-3)] mb-1"><span>Connected WiFi devices · last 48 h (OSS telemetry)</span><span>{ev.length} events</span></div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-[70px]" role="img" aria-label="WiFi client telemetry">
        <line x1={0} x2={W} y1={H - 6} y2={H - 6} stroke="rgba(160,150,240,.2)" />
        {fail >= 0 && <><rect x={x(fail)} y={0} width={(back > 0 ? x(back) : W) - x(fail)} height={H - 6} fill="rgba(208,59,59,.10)" />
          <line x1={x(fail)} x2={x(fail)} y1={0} y2={H - 6} stroke="var(--color-crit)" strokeDasharray="3 3" />
          <text x={Math.min(x(fail) + 4, W - 280)} y={11} fontSize={9.5} fill="var(--color-crit)">{time} · {fe.event} (fw {fe.firmware})</text></>}
        <path d={path} fill="none" stroke="var(--color-agent-tech)" strokeWidth={2} />
        {pts.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r={2.5} fill="var(--color-agent-tech)"><title>{`${String(ev[i].ts).slice(0, 16).replace("T", " ")} · ${ev[i].event} · ${v} devices`}</title></circle>)}
        {back > 0 && <circle cx={x(back)} cy={y(pts[back])} r={4} fill="var(--color-ok)" />}
      </svg>
    </div>
  );
}

export function RoutingCard({ s }: { s: ConvState }) {
  const items = Object.entries(s.routing);
  return (
    <Card title="Dynamic model selection · Unity AI Gateway" icon={GitBranch}>
      {items.length === 0 ? <Empty text="Each agent picks a model service by use-case policy (accuracy, cost, latency); the gateway routes it (A/B split + ordered fallbacks + rate limits)." /> : (
        <div className="space-y-2">
          {items.map(([k, r]: any) => (
            <div key={k} className="rounded-xl border border-white/10 px-3 py-2 text-[11.5px]" style={{ borderLeft: `3px solid ${AGENT_COLOR[k]}` }}>
              <div className="flex justify-between"><b className="text-[var(--color-ink)]">{r.use_case}</b><span className="text-[var(--color-ink-3)]">{r.prompt_version}</span></div>
              <div className="text-[var(--color-ink-2)] font-mono text-[10.5px]">{r.model_service}</div>
              <div className="text-[var(--color-ink-3)]">{r.policy}</div>
              <div className="flex flex-wrap gap-1.5 mt-1">
                {r.context_tokens_est && <span className="px-1.5 py-0.5 rounded bg-white/5">case file ≈ {Number(r.context_tokens_est).toLocaleString("en-IE")} tokens</span>}
                {s.activeModels[k] && <span className="px-1.5 py-0.5 rounded border border-[var(--color-ok)]/60 text-[var(--color-ok)]">✓ served by {shortModel(s.activeModels[k])}</span>}
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
