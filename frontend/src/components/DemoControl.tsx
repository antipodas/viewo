import { useCallback, useEffect, useRef, useState } from "react";
import { CalendarDays, CircleCheck, ExternalLink, Loader2, RefreshCw, RotateCcw, Router, TriangleAlert, Trash2, Workflow } from "lucide-react";
import { getJSON, num } from "../lib/api";
import { Card } from "./Insights";

/* Demo control: start the demo from zero and load the data for the day of the demo.
   · Reset (seconds): claims, tickets, remote actions (bss_ops, via the MCP supervisor tool) + sessions and live conversations (agent_state).
   · Reset + load data for a day (~4–5 min): the reset, then job viewo-demo-prepare re-anchors router telemetry, known issues and
     incidents to that day (selective Lakeflow refresh) and re-syncs the Lakebase serving tables. */

type Run = { run_id: number; url?: string; start?: number; end?: number | null; state?: string; result?: string | null; message?: string; anchor?: string | null;
  tasks: { key: string; state?: string; result?: string | null }[] };

const TASK_LABEL: Record<string, string> = { prepare_network_data: "Re-anchor network data + selective pipeline refresh", refresh_serving: "Re-sync Lakebase serving tables + AI Search" };
const done = (r?: Run) => !!r && ["TERMINATED", "SKIPPED", "INTERNAL_ERROR"].includes(r.state ?? "");
const fmtDay = (d?: string | null) => d ? new Date(`${d}T12:00:00`).toLocaleDateString("en-IE", { weekday: "short", day: "numeric", month: "short", year: "numeric" }) : "—";

export function DemoControlView() {
  const [d, setD] = useState<any>();
  const [err, setErr] = useState<string>();
  const [anchor, setAnchor] = useState<string>("");
  const [busy, setBusy] = useState<"reset" | "prepare" | null>(null);
  const [lastReset, setLastReset] = useState<any>();
  const [run, setRun] = useState<Run>();
  const timer = useRef<number>();

  const load = useCallback(() => getJSON<any>("/api/demo/status").then((x) => {
    setD(x); setErr(undefined);
    setAnchor((a) => a || x.today);
    const active = (x.runs ?? []).find((r: Run) => !done(r));
    if (active) setRun((cur) => cur ?? active);
  }).catch((e) => setErr(String(e))), []);
  useEffect(() => { void load(); }, [load]);

  useEffect(() => { // poll the running job
    window.clearInterval(timer.current);
    if (!run || done(run)) return;
    timer.current = window.setInterval(async () => {
      try {
        const r = await getJSON<Run>(`/api/demo/run/${run.run_id}`);
        setRun(r);
        if (done(r)) { window.clearInterval(timer.current); void load(); }
      } catch { /* keep polling */ }
    }, 5000);
    return () => window.clearInterval(timer.current);
  }, [run?.run_id, run?.state, load]);

  const post = async (url: string, body?: any) => {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });
    const j = await r.json().catch(() => ({ ok: false, error: `HTTP ${r.status}` }));
    if (!r.ok || j.ok === false) throw new Error(j.error ?? j.detail ?? `HTTP ${r.status}`);
    return j;
  };
  const reset = async () => {
    if (!window.confirm("Delete every claim, ticket, remote action, session and live conversation written by the demo?\n\nMLflow traces and the Unity Catalog history are kept.")) return;
    setBusy("reset"); setErr(undefined);
    try { setLastReset(await post("/api/demo/reset")); await load(); } catch (e) { setErr(String(e)); } finally { setBusy(null); }
  };
  const prepare = async () => {
    if (!window.confirm(`Reset the demo and load the data for ${fmtDay(anchor)}?\n\nThe agent will say the WiFi went down "last night" on that day. Takes about 4–5 minutes; calls made meanwhile may read old router data.`)) return;
    setBusy("prepare"); setErr(undefined);
    try {
      const j = await post("/api/demo/prepare", { anchor });
      setLastReset(j);
      setRun({ run_id: j.run_id, state: "PENDING", anchor: j.anchor, tasks: [] });
      await load();
    } catch (e) { setErr(String(e)); } finally { setBusy(null); }
  };

  if (!d && !err) return <div className="p-8 grid grid-cols-3 gap-4">{Array.from({ length: 3 }).map((_, i) => <div key={i} className="h-40 rounded-2xl shimmer" />)}</div>;
  const g = d?.golden_router ?? {};
  const writes = { ...(d?.bss_ops ?? {}), ...(d?.agent_state ?? {}) };
  const running = !!run && !done(run);

  return (
    <div className="p-5 grid grid-cols-12 gap-4">
      <div className="col-span-12 flex items-center justify-between">
        <div><div className="text-[18px] font-semibold">Demo control · start from zero, data ready for the day</div>
          <div className="text-[12px] text-[var(--color-ink-3)]">For the presenter: run this before the session (the day before or one hour before), not in front of the customer.</div></div>
        <button onClick={() => void load()} className="text-[12px] px-3 py-1.5 rounded-lg border border-white/15 hover:border-[var(--color-accent)] inline-flex items-center gap-1.5"><RefreshCw size={13} />Refresh status</button>
      </div>
      {err && <div className="col-span-12 text-[12px] text-[var(--color-crit)] glass rounded-xl px-4 py-2">✕ {err}</div>}

      {d && <>
        <div className={`col-span-12 rounded-2xl px-5 py-4 flex items-center gap-4 border ${d.data_ready ? "border-[var(--color-ok)]/50 bg-[var(--color-ok)]/10" : "border-[var(--color-warn)]/50 bg-[var(--color-warn)]/10"}`}>
          {d.data_ready ? <CircleCheck size={28} className="text-[var(--color-ok)] shrink-0" /> : <TriangleAlert size={28} className="text-[var(--color-warn)] shrink-0" />}
          <div className="flex-1">
            <div className="text-[15px] font-semibold">{d.data_ready ? "Data ready for today's demo" : "The data is not anchored to today"}</div>
            <div className="text-[12.5px] text-[var(--color-ink-2)]">
              Today in Ireland: <b>{fmtDay(d.today)}</b> · the golden router's WiFi failure is on <b>{fmtDay(d.data_failure_day)}</b>
              {d.data_ready ? " = yesterday → the agent says “since last night at …”." : ` → the agent would say “since ${fmtDay(d.data_failure_day)}” instead of “last night”. Use “Reset + load data” below.`}
            </div>
          </div>
          <div className="text-right text-[11px] text-[var(--color-ink-3)]">pending demo writes<div className="text-[22px] font-bold text-[var(--color-ink)] tabular-nums">{num(Number(writes.claims ?? 0) + Number(writes.tickets ?? 0) + Number(writes.remote_actions ?? 0) + Number(writes.sessions ?? 0))}</div></div>
        </div>

        <Card className="col-span-4" title="What the agents will see now · golden router" icon={Router} right={d.lakebase_ms != null ? <span className="text-[10.5px] text-[var(--color-accent)]">Lakebase {Number(d.lakebase_ms).toFixed(0)} ms</span> : null}>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-[12px]">
            {[["Router", g.router_serial], ["WiFi LED", g.wifi_led], ["Firmware", g.firmware_version], ["Known issue", g.known_issue_id ?? "none"],
              ["WiFi failure (UTC)", String(g.wifi_failure_ts ?? "—").replace("T", " ").slice(0, 16)], ["Last event (UTC)", String(g.last_event_ts ?? "—").replace("T", " ").slice(0, 16)]].map(([k, v]) =>
              <div key={k} className="contents"><dt className="text-[var(--color-ink-3)]">{k}</dt><dd className={k === "WiFi LED" ? (v === "off" ? "text-[var(--color-serious)]" : "text-[var(--color-ok)]") : ""}>{v ?? "—"}</dd></div>)}
          </dl>
          <div className="text-[10.5px] text-[var(--color-ink-3)] mt-2">From serving.router_status in Lakebase (the table the MCP tool reads). Expected for the story: WiFi off, firmware 3.4.2, KI-2026-117, failure yesterday 21:07 UTC (spoken as 10:07 pm Irish time).</div>
        </Card>

        <Card className="col-span-4" title="Demo writes in Lakebase · cleared by a reset" icon={Trash2}>
          <table className="w-full text-[12px]"><tbody>
            {[["Refund claims", "bss_ops.billing_claims", writes.claims], ["Technical tickets", "bss_ops.tech_tickets", writes.tickets], ["Remote actions (reboots)", "bss_ops.remote_actions", writes.remote_actions],
              ["Sessions (call memory)", "agent_state.sessions", writes.sessions], ["Live conversations", "agent_state.conversations", writes.conversations], ["Agent steps", "agent_state.agent_steps", writes.agent_steps]].map(([l, t, n]) =>
              <tr key={t} className="border-t border-white/5"><td className="py-1.5">{l}<div className="font-mono text-[10px] text-[var(--color-ink-3)]">{t}</div></td><td className="text-right tabular-nums">{n == null ? "—" : num(n)}</td></tr>)}
          </tbody></table>
          <div className="text-[10.5px] text-[var(--color-ink-3)] mt-2">Kept on purpose: MLflow traces, the evaluation results and the Lakehouse Sync history in Unity Catalog (the dashboard keeps the audit trail).</div>
        </Card>

        <Card className="col-span-4" title="Actions" icon={RotateCcw}>
          <div className="space-y-4">
            <div>
              <button disabled={!!busy || running || d.reset_enabled === false || d.can_control === false} onClick={reset} className="w-full text-[13px] px-3 py-2 rounded-lg border border-white/20 hover:border-[var(--color-accent)] inline-flex items-center justify-center gap-2 disabled:opacity-40">
                {busy === "reset" ? <Loader2 size={14} className="animate-spin" /> : <RotateCcw size={14} />}Reset the demo to zero</button>
              <div className="text-[11px] text-[var(--color-ink-3)] mt-1">Seconds. Empties the tables on the left. Use it between rehearsals or before the session.</div>
            </div>
            <div>
              <label className="text-[11px] text-[var(--color-ink-3)] flex items-center gap-1.5 mb-1"><CalendarDays size={12} />Day of the demo</label>
              <input type="date" value={anchor} onChange={(e) => setAnchor(e.target.value)} className="w-full bg-white/5 rounded-lg px-3 py-1.5 text-[12.5px] border border-white/10 [color-scheme:dark]" />
              <button disabled={!!busy || running || !anchor || d.reset_enabled === false || d.can_control === false} onClick={prepare} className="mt-2 w-full text-[13px] px-3 py-2 rounded-lg bg-[var(--color-brand)] inline-flex items-center justify-center gap-2 disabled:opacity-40">
                {busy === "prepare" || running ? <Loader2 size={14} className="animate-spin" /> : <Workflow size={14} />}Reset + load data for this day</button>
              <div className="text-[11px] text-[var(--color-ink-3)] mt-1">~4–5 min. The reset, then job <b>viewo-demo-prepare</b>: telemetry, known issue and incidents re-anchored so the failure is the evening before this day; billing, customers and pilot history unchanged.</div>
            </div>
            {d.can_control === false && <div className="text-[11px] text-[var(--color-warn)]">Only the presenters listed in VIEWO_DEMO_ADMINS can reset or load demo data (you can still see the status).</div>}
            {d.reset_enabled === false && <div className="text-[11px] text-[var(--color-warn)]">Demo controls are disabled on the MCP server (VIEWO_DEMO_CONTROLS ≠ on).</div>}
            {lastReset && <div className="text-[11px] text-[var(--color-ok)]">✓ Reset: {Object.entries({ ...(lastReset.bss_ops?.deleted ?? {}), ...(lastReset.agent_state ?? {}) }).map(([k, v]) => `${v} ${k.replaceAll("_", " ")}`).join(" · ") || "nothing to delete"}{lastReset.bss_ops?.error ? ` · ${lastReset.bss_ops.error}` : ""}</div>}
          </div>
        </Card>

        <Card className="col-span-7" title="Data load for the demo day · job progress" icon={Workflow} right={run?.url ? <a href={run.url} target="_blank" rel="noreferrer" className="text-[11px] text-[var(--color-accent)] inline-flex items-center gap-1">open the job run <ExternalLink size={11} /></a> : null}>
          {!run ? <div className="text-[12px] text-[var(--color-ink-3)]">No load running. Last runs below.</div> : <div className="space-y-2">
            <div className="text-[12.5px]">Run <span className="font-mono">{run.run_id}</span> · day <b>{fmtDay(run.anchor)}</b> · <RunState r={run} /></div>
            {(run.tasks.length ? run.tasks : Object.keys(TASK_LABEL).map((key) => ({ key, state: "PENDING" }))).map((t: any, i: number) => (
              <div key={t.key} className="flex items-center gap-2 text-[12px]">
                <span className="w-5 h-5 rounded-full grid place-items-center text-[10px] font-bold bg-white/10">{i + 1}</span>
                <span className="flex-1">{TASK_LABEL[t.key] ?? t.key}</span><TaskState state={t.state} result={t.result} />
              </div>))}
            {run.message && done(run) && run.result !== "SUCCESS" && <div className="text-[11px] text-[var(--color-crit)]">{run.message}</div>}
          </div>}
          {(d.runs ?? []).length > 0 && <table className="w-full text-[11.5px] mt-4"><thead><tr className="text-[10px] uppercase text-[var(--color-ink-3)]"><th className="text-left py-1">Last runs</th><th className="text-left">Demo day</th><th className="text-left">Started</th><th className="text-right">Result</th></tr></thead>
            <tbody>{d.runs.map((r: Run) => <tr key={r.run_id} className="border-t border-white/5"><td className="py-1.5"><a className="font-mono text-[var(--color-accent)]" href={r.url} target="_blank" rel="noreferrer">{r.run_id}</a></td>
              <td>{r.anchor ?? "today"}</td><td>{r.start ? new Date(r.start).toLocaleString("en-IE", { dateStyle: "short", timeStyle: "short" }) : "—"}</td><td className="text-right"><RunState r={r} /></td></tr>)}</tbody></table>}
          {d.runs_error && <div className="text-[11px] text-[var(--color-warn)] mt-2">Job runs unavailable: {d.runs_error}</div>}
        </Card>

        <Card className="col-span-5" title="Checklist before the session" icon={CircleCheck}>
          <ol className="text-[12px] text-[var(--color-ink-2)] space-y-1.5 list-decimal pl-4">
            <li>The day before (or ≥ 1 h before): <b>Reset + load data</b> for the demo day; wait for both steps ✓ and the green banner.</li>
            <li>Just before: <b>Reset the demo to zero</b> if you rehearsed after loading.</li>
            <li>Warm the agents with one rehearsal call (first call after idle is slower), then reset again.</li>
            <li>Check the gateway policies: <span className="font-mono text-[11px]">scripts/attach_service_policies.py --dry-run</span>.</li>
            <li>Open the tabs you will show: AI Runtime, Architecture, Governance (Genie), the dashboard.</li>
          </ol>
          <div className="text-[10.5px] text-[var(--color-ink-3)] mt-3">Same from a terminal: <span className="font-mono">databricks bundle run viewo_demo_prepare --params anchor=YYYY-MM-DD</span> (README → “Prepare the data for the demo day”).</div>
        </Card>
      </>}
    </div>
  );
}

function RunState({ r }: { r: Run }) {
  if (!done(r)) return <span className="text-[var(--color-accent)] inline-flex items-center gap-1"><Loader2 size={11} className="animate-spin" />{(r.state ?? "pending").toLowerCase()}</span>;
  return r.result === "SUCCESS" ? <span className="text-[var(--color-ok)]">✓ success</span> : <span className="text-[var(--color-crit)]">✕ {(r.result ?? r.state ?? "failed").toLowerCase()}</span>;
}

function TaskState({ state, result }: { state?: string; result?: string | null }) {
  if (result === "SUCCESS") return <span className="text-[11px] text-[var(--color-ok)]">✓ done</span>;
  if (result) return <span className="text-[11px] text-[var(--color-crit)]">✕ {result.toLowerCase()}</span>;
  if (state === "RUNNING") return <span className="text-[11px] text-[var(--color-accent)] inline-flex items-center gap-1"><Loader2 size={11} className="animate-spin" />running</span>;
  return <span className="text-[11px] text-[var(--color-ink-3)]">{(state ?? "pending").toLowerCase()}</span>;
}
