import { useEffect, useState } from "react";
import { Bot, Brain as BrainIcon, Cpu, Database, FileSearch, Network, Receipt, Router, Shield, User, Wrench } from "lucide-react";
import type { ConvState, StepRow } from "../lib/useConversation";

export const AGENT_COLOR: Record<string, string> = {
  orchestrator: "var(--color-agent-orch)", billing_agent: "var(--color-agent-bill)", tech_support_agent: "var(--color-agent-tech)",
  orch: "var(--color-agent-orch)", billing: "var(--color-agent-bill)", tech: "var(--color-agent-tech)",
};
export const AGENT_LABEL: Record<string, string> = { orchestrator: "Orchestrator", billing_agent: "Billing Agent", tech_support_agent: "Tech Support Agent", retention_agent: "Retention Agent" };

type Node = { id: string; x: number; y: number; label: string; sub: string; icon: any; color?: string; w?: number };
const NODES: Node[] = [
  { id: "client", x: 70, y: 205, label: "Customer", sub: "voice · Azure Speech", icon: User },
  { id: "orch", x: 255, y: 205, label: "AI Agents Orchestrator", sub: "LangGraph · v1.2", icon: BrainIcon, color: "var(--color-agent-orch)", w: 172 },
  { id: "crm", x: 255, y: 72, label: "CRM", sub: "MCP · identity (PIN hash)", icon: User },
  { id: "registry", x: 255, y: 330, label: "Agent Registry", sub: "UC · A2A agent cards", icon: Network },
  { id: "billing", x: 495, y: 120, label: "Billing AI Agent", sub: "pro-code · v1.1", icon: Receipt, color: "var(--color-agent-bill)", w: 160 },
  { id: "tech", x: 495, y: 290, label: "Tech Support AI Agent", sub: "pro-code · v1.1", icon: Wrench, color: "var(--color-agent-tech)", w: 170 },
  { id: "bss", x: 705, y: 70, label: "BSS · Billing", sub: "MCP · bills, CDRs", icon: Database },
  { id: "oss", x: 705, y: 205, label: "OSS · Network", sub: "MCP · router telemetry", icon: Router },
  { id: "search", x: 705, y: 330, label: "AI Search", sub: "hybrid RAG · manuals", icon: FileSearch },
];
const EDGES: [string, string][] = [["client", "orch"], ["orch", "crm"], ["orch", "registry"], ["orch", "billing"], ["orch", "tech"],
  ["billing", "bss"], ["tech", "oss"], ["tech", "search"]];
const GATEWAY_Y = 418;
const CHIP_W = 104, CHIP_X0 = 300;  // 3 served-model chips inside the gateway bar (x 40–740), right of its subtitle

const pos = (id: string) => NODES.find((n) => n.id === id)!;

/** Model label inside a gateway chip: compressed to the chip width when long, so it never overlaps the next chip. */
function ChipText({ label }: { label: string }) {
  const max = CHIP_W - 8, fit = label.length * 4.9 > max;  // ~4.9 px per char at 8.5 px semibold
  return <text x={CHIP_W / 2} y={21} textAnchor="middle" fontSize={8.5} fontWeight={600} fill="var(--color-ink)"
    {...(fit ? { textLength: max, lengthAdjust: "spacingAndGlyphs" } : {})}><title>{label}</title>{label}</text>;
}

export function Brain({ s }: { s: ConvState }) {
  const [, tick] = useState(0);
  useEffect(() => { const i = setInterval(() => tick((x) => x + 1), 250); return () => clearInterval(i); }, []);
  const now = Date.now();
  const on = (id: string, ms = 2200) => (s.active[id] ?? 0) > now - ms;

  return (
    <div className="relative">
      <svg viewBox="0 0 800 470" className="w-full h-auto max-h-[400px] select-none" role="img" aria-label="Live agent graph">
        <defs>
          <filter id="glow"><feGaussianBlur stdDeviation="4" result="b" /><feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
          <linearGradient id="gw" x1="0" x2="1"><stop offset="0" stopColor="#5b2eff" stopOpacity="0.3" /><stop offset="1" stopColor="#00c2a8" stopOpacity="0.22" /></linearGradient>
        </defs>
        {/* MCP band */}
        <rect x={625} y={30} width={160} height={345} rx={16} fill="rgba(0,194,168,0.05)" stroke="rgba(0,194,168,0.28)" strokeDasharray="4 5" />
        <text x={705} y={392} textAnchor="middle" fontSize={10} fill="var(--color-ink-3)" letterSpacing="0.12em">MCP · VIEWO SYSTEMS ON LAKEBASE</text>
        {/* edges */}
        {EDGES.map(([a, b]) => {
          const A = pos(a), B = pos(b);
          const active = on(a) && on(b);
          return <g key={a + b}>
            <line x1={A.x} y1={A.y} x2={B.x} y2={B.y} stroke="rgba(160,150,240,0.18)" strokeWidth={2} />
            {active && <line x1={A.x} y1={A.y} x2={B.x} y2={B.y} stroke={pos(b).color ?? "#00c2a8"} strokeWidth={2} className="flow" filter="url(#glow)" />}
          </g>;
        })}
        {/* agents → gateway */}
        {["orch", "billing", "tech"].map((id) => {
          const A = pos(id); const active = on(id) && on("gateway");
          return <g key={id}>
            <path d={`M${A.x},${A.y + 22} C${A.x},${A.y + 90} ${A.x},${GATEWAY_Y - 60} ${A.x},${GATEWAY_Y - 18}`} fill="none" stroke="rgba(160,150,240,0.12)" strokeWidth={2} />
            {active && <path d={`M${A.x},${A.y + 22} C${A.x},${A.y + 90} ${A.x},${GATEWAY_Y - 60} ${A.x},${GATEWAY_Y - 18}`} fill="none" stroke={A.color} strokeWidth={2} className="flow" filter="url(#glow)" />}
          </g>;
        })}
        {/* Unity AI Gateway */}
        <g>
          <rect x={40} y={GATEWAY_Y - 18} width={700} height={44} rx={22} fill="url(#gw)" stroke={on("gateway") ? "#00c2a8" : "rgba(160,150,240,0.35)"} strokeWidth={on("gateway") ? 2 : 1} filter={on("gateway") ? "url(#glow)" : undefined} />
          <text x={60} y={GATEWAY_Y + 3} fontSize={12} fontWeight={700} fill="var(--color-ink)">Unity AI Gateway</text>
          <text x={60} y={GATEWAY_Y + 17} fontSize={9.5} fill="var(--color-ink-2)">routing · fallbacks · rate limits · guardrails</text>
          {(["orch", "billing", "tech"] as const).map((id, i) => s.activeModels[id] && (
            <g key={id} transform={`translate(${CHIP_X0 + i * (CHIP_W + 8)}, ${GATEWAY_Y - 9})`}>
              <rect width={CHIP_W} height={26} rx={8} fill="rgba(10,8,32,0.8)" stroke={AGENT_COLOR[id]} />
              <text x={CHIP_W / 2} y={11} textAnchor="middle" fontSize={8} fill="var(--color-ink-3)">{id === "orch" ? "orchestrator" : id}</text>
              <ChipText label={shortModel(s.activeModels[id])} />
            </g>
          ))}
          {on("guard", 2600) && <g transform={`translate(746, ${GATEWAY_Y - 13})`}><circle r={15} cx={15} cy={13} fill="rgba(250,178,25,0.15)" stroke="var(--color-warn)" className="" /><Shield x={6} y={4} width={18} height={18} color="#fab219" /></g>}
        </g>
        {/* nodes */}
        {NODES.map((n) => {
          const active = on(n.id); const w = n.w ?? 128; const Icon = n.icon;
          return <g key={n.id} transform={`translate(${n.x - w / 2}, ${n.y - 22})`}>
            {active && <rect width={w} height={44} rx={14} fill="none" stroke={n.color ?? "#00c2a8"} strokeWidth={2} className="pulse-ring" />}
            <rect width={w} height={44} rx={14} fill={active ? "rgba(34,29,87,0.96)" : "rgba(21,18,58,0.94)"} stroke={active ? (n.color ?? "#00c2a8") : "rgba(160,150,240,0.22)"} strokeWidth={active ? 2 : 1} filter={active ? "url(#glow)" : undefined} />
            <foreignObject x={8} y={11} width={22} height={22}><Icon size={18} color={n.color ?? "#7fe3d4"} /></foreignObject>
            <text x={34} y={19} fontSize={11.5} fontWeight={650} fill="var(--color-ink)">{n.label}</text>
            <text x={34} y={33} fontSize={9.5} fill="var(--color-ink-3)">{n.sub}</text>
          </g>;
        })}
      </svg>
    </div>
  );
}

const shortOne = (m: string) => m.replace(/^.*\./, "").replace(/_llm$/, "").replace("claude-", "").replace("-5-5", " 5.5").replace("-4-6", " 4.6")
  .replace("-4-8", " 4.8").replace("llama-4-maverick", "llama4").replace("gpt-oss-120b", "gpt-oss").replace("gpt-5-4-mini", "gpt-5.4 mini");

/** "claude-haiku-5-5" → "haiku 5.5"; an A/B split the gateway did not resolve ("a|b") → "sonnet 5.5 / gpt-oss";
 *  anything else (e.g. a model service name "viewo_care.ai.wifi_support_llm") → its short name. */
export function shortModel(m?: string) {
  if (!m) return "";
  return m.split("|").map(shortOne).join(" / ");
}

const TYPE_ICON: Record<string, any> = { llm: Cpu, tool: Database, rag: FileSearch, guardrail: Shield, registry: Network, auth: User };

export function Timeline({ steps }: { steps: StepRow[] }) {
  const rows = [...steps].reverse();
  return (
    <div className="scroll-thin overflow-auto max-h-[260px] pr-1">
      <table className="w-full text-[12px]">
        <thead className="sticky top-0 bg-[var(--color-navy-850)]">
          <tr className="text-[10px] uppercase tracking-wider text-[var(--color-ink-3)]">
            <th className="text-left py-1.5 font-semibold">t</th><th className="text-left font-semibold">Agent</th><th className="text-left font-semibold">Step</th>
            <th className="text-left font-semibold">Served model</th><th className="text-right font-semibold">Latency</th><th className="text-right font-semibold">Cost</th>
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={6} className="py-6 text-center text-[var(--color-ink-3)]">Reasoning steps, tool calls and served models appear here in real time.</td></tr>}
          {rows.map((r, i) => {
            const Icon = TYPE_ICON[r.step_type] ?? Bot;
            const bad = r.status !== "ok";
            return <tr key={rows.length - i} className="border-t border-white/5 fade-up">
              <td className="py-1.5 tabular-nums text-[var(--color-ink-3)]">{(r.t / 1000).toFixed(1)}s</td>
              <td><span className="inline-flex items-center gap-1.5"><span className="w-2 h-2 rounded-full" style={{ background: AGENT_COLOR[r.agent] }} />{AGENT_LABEL[r.agent] ?? r.agent}</span></td>
              <td><span className="inline-flex items-center gap-1.5 text-[var(--color-ink)]"><Icon size={13} className="text-[var(--color-ink-3)]" />{r.step_name}{bad && <span className="ml-1 text-[10px] text-[var(--color-serious)]">⚠ {r.status}</span>}</span></td>
              <td className="text-[var(--color-ink-2)]">{shortModel(r.model)}</td>
              <td className="text-right tabular-nums text-[var(--color-ink-2)]">{r.latency_ms.toLocaleString("en-IE")} ms</td>
              <td className="text-right tabular-nums text-[var(--color-ink-2)]">{r.cost_eur ? "€" + r.cost_eur.toFixed(4) : "—"}</td>
            </tr>;
          })}
        </tbody>
      </table>
    </div>
  );
}
