import { useCallback, useRef, useState } from "react";
import { AgentEvent, newSession, sendMessage } from "./api";

export type Msg = { role: "user" | "assistant"; text: string; kind?: "interim" | "partial" | "final"; traceId?: string };
export type StepRow = { agent: string; step_type: string; step_name: string; model?: string; model_service?: string; latency_ms: number; cost_eur: number; status: string; t: number };
export type LakebaseHit = { tool: string; ms: number; t: number };

export type ConvState = {
  sessionId?: string;
  experimentUrl?: string;
  messages: Msg[];
  events: AgentEvent[];
  steps: StepRow[];
  perception?: any;
  customer?: any;
  auth?: string;
  invoice?: any;
  router?: any;
  remote?: any;
  routing: Record<string, any>;
  discovery?: any[];
  guardrails: AgentEvent[];
  lakebase: LakebaseHit[];               // MCP tool calls served from Lakebase (latency proof point)
  kb?: any[];
  analyses: Record<string, any>;
  active: Record<string, number>;      // node id -> last activity ts
  activeModels: Record<string, string>; // agent -> served model
  turn?: { latency_ms?: number; cost_eur?: number; tokens?: number; steps?: number; ttft_ms?: number };
  session?: { cost_eur: number; tokens: number; turns: number; refunded_eur: number };
  busy: boolean;
  lastTraceId?: string;
  error?: string;
};

const init: ConvState = { messages: [], events: [], steps: [], routing: {}, guardrails: [], lakebase: [], analyses: {}, active: {}, activeModels: {}, busy: false };

const SYSTEM_NODE: Record<string, string> = { crm: "crm", bss: "bss", oss: "oss", kb: "search" };

export function useConversation(onAssistantSpeech?: (text: string) => void) {
  const [s, setS] = useState<ConvState>(init);
  const ref = useRef(s);
  ref.current = s;

  const start = useCallback(async (channel = "voice") => {
    const r = await newSession(channel);
    setS({ ...init, sessionId: r.session_id, experimentUrl: r.experiment_url, messages: [{ role: "assistant", text: r.greeting, kind: "final" }] });
    onAssistantSpeech?.(r.greeting);
    return r;
  }, [onAssistantSpeech]);

  const reduce = useCallback((e: AgentEvent) => {
    setS((p) => {
      const n: ConvState = { ...p, events: [...p.events, e].slice(-400), active: { ...p.active } };
      const now = Date.now();
      const agentNode = e.agent === "billing_agent" ? "billing" : e.agent === "tech_support_agent" ? "tech" : "orch";
      switch (e.type) {
        case "perception": n.perception = e; n.active.orch = now; break;
        case "auth": n.auth = e.status; n.active.crm = now; break;
        case "customer": n.customer = e.customer; break;
        case "discovery": n.discovery = e.agents; n.active.registry = now; break;
        case "a2a": n.active.billing = now; n.active.tech = now; break;
        case "llm_start": n.active[agentNode] = now; n.active.gateway = now; break;
        case "llm_end":
          n.active.gateway = now; n.active[agentNode] = now;
          n.activeModels = { ...p.activeModels, [agentNode]: e.served_model };
          break;
        case "tool_start": {
          const sys = e.tool === "kb_search" ? "search" : SYSTEM_NODE[String(e.tool).split("_")[0]] ?? "mcp";
          n.active[sys] = now; n.active.mcp = now; n.active[agentNode] = now; break;
        }
        case "tool_end":
          n.active.mcp = now;
          if (e.lakebase_ms != null) n.lakebase = [...p.lakebase, { tool: e.tool, ms: Number(e.lakebase_ms), t: e.t ?? 0 }].slice(-40);
          break;
        case "rag": n.kb = e.chunks; n.active.search = now; break;
        case "routing": n.routing = { ...p.routing, [agentNode]: e }; break;
        case "guardrail": n.guardrails = [...p.guardrails, e]; n.active.guard = now; break;
        case "analysis": n.analyses = { ...p.analyses, [e.agent!]: e.analysis }; break;
        case "artifact":
          if (e.artifact.kind === "invoice_comparison") n.invoice = e.artifact;
          if (e.artifact.kind === "router_diagnosis") n.router = e.artifact;
          if (e.artifact.kind === "remote_action") n.remote = e.artifact;
          break;
        case "step": n.steps = [...p.steps, { ...e.step, t: e.t }].slice(-200); break;
        case "assistant_interim":
          n.messages = [...p.messages, { role: "assistant", text: e.text, kind: e.partial ? "partial" : "interim" }];
          break;
        case "assistant_message":
          if (!e.already_spoken) n.messages = [...p.messages, { role: "assistant", text: e.text, kind: "final", traceId: e.trace_id }];
          n.lastTraceId = e.trace_id; n.active.client = now;
          break;
        case "turn_end": n.turn = e as any; n.session = e.session_totals; break;
        case "error": n.error = e.error; break;
      }
      return n;
    });
    if ((e.type === "assistant_interim" || e.type === "assistant_message") && e.text && !e.already_spoken) onAssistantSpeech?.(e.text);
  }, [onAssistantSpeech]);

  const send = useCallback(async (text: string) => {
    const sid = ref.current.sessionId;
    if (!sid || !text.trim()) return;
    setS((p) => ({ ...p, busy: true, error: undefined, turn: undefined, messages: [...p.messages, { role: "user", text, kind: "final" }], active: { ...p.active, client: Date.now(), orch: Date.now() } }));
    try {
      await sendMessage(sid, text, reduce);
    } catch (err: any) {
      setS((p) => ({ ...p, error: String(err) }));
    } finally {
      setS((p) => ({ ...p, busy: false }));
    }
  }, [reduce]);

  return { s, start, send };
}
