import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Activity, Brain as BrainIcon, Factory, ExternalLink, Layers, RotateCcw, ShieldCheck, ThumbsDown, ThumbsUp } from "lucide-react";
import { Brain, Timeline } from "./components/Brain";
import { Phone } from "./components/Phone";
import { CostCard, CustomerCard, GuardrailsCard, LakebaseCard, PerceptionCard, Card } from "./components/Insights";
import { InvoiceCard, RouterCard, RoutingCard } from "./components/Artifacts";
import { FactoryView } from "./components/Factory";
import { GovernanceView } from "./components/Governance";
import { ArchitectureView } from "./components/Architecture";
import { DemoControlView } from "./components/DemoControl";
import { useConversation } from "./lib/useConversation";
import { VoiceChannel } from "./lib/speech";
import { sendFeedback } from "./lib/api";

type Tab = "runtime" | "factory" | "governance" | "architecture" | "demo";

export default function App() {
  const [tab, setTab] = useState<Tab>("runtime");
  return (
    <div className="min-h-full flex flex-col">
      <header className="h-16 px-6 flex items-center gap-6 border-b border-white/10 bg-[rgba(10,8,32,0.78)] backdrop-blur sticky top-0 z-40">
        <img src="/brand/viewo-wordmark-white.svg" alt="Viewo Telecom" className="h-8" />
        <div className="leading-tight border-l border-white/15 pl-5">
          <div className="text-[14px] font-semibold">Viewo Telecom · Agentic Care</div>
          <div className="text-[11px] text-[var(--color-ink-3)]">Customer care · billing & broadband · fictional operator, synthetic data</div>
        </div>
        <nav className="ml-6 flex gap-1 bg-white/5 rounded-xl p-1">
          {([["runtime", "AI Runtime · Live call", Activity], ["factory", "AI Factory", Factory], ["governance", "Governance & Observability", ShieldCheck], ["architecture", "Architecture", Layers], ["demo", "Demo control", RotateCcw]] as const).map(([id, label, Icon]) => (
            <button key={id} onClick={() => setTab(id)} className={`px-3.5 py-1.5 rounded-lg text-[12.5px] font-medium inline-flex items-center gap-1.5 transition ${tab === id ? "bg-[var(--color-brand)] text-white shadow" : "text-[var(--color-ink-2)] hover:text-white"}`}>
              <Icon size={14} />{label}</button>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2 text-[11px] text-[var(--color-ink-3)]">
          <span className="w-2 h-2 rounded-full bg-[var(--color-ok)] shadow-[0_0_8px_#0ca30c]" aria-hidden /> <span className="sr-only">Status:</span>Live · Azure West Europe
        </div>
      </header>
      <main className="flex-1">
        <div className={tab === "runtime" ? "" : "hidden"}><RuntimeView /></div>
        {tab === "factory" && <FactoryView />}
        {tab === "governance" && <GovernanceView />}
        {tab === "architecture" && <ArchitectureView />}
        {tab === "demo" && <DemoControlView />}
      </main>
      <footer className="px-6 py-3 border-t border-white/10 text-[11px] text-[var(--color-ink-3)] flex flex-wrap gap-x-4 gap-y-1 justify-between">
        <span><b className="text-[var(--color-ink-2)]">Viewo Telecom · Agentic Care</b> — Viewo is a fictional operator; all customer data is synthetic.</span>
        <span>Built on the Databricks Data Intelligence Platform (Lakeflow · Unity Catalog · Lakebase · Unity AI Gateway · MLflow · Genie · Databricks Apps)</span>
      </footer>
    </div>
  );
}

function RuntimeView() {
  const voice = useMemo(() => new VoiceChannel(), []);
  const [voiceOn, setVoiceOn] = useState(true);
  const [inCall, setInCall] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [muted, setMuted] = useState(false);
  const [partial, setPartial] = useState("");
  const [voiceErr, setVoiceErr] = useState<string>();
  const [fb, setFb] = useState<Record<string, boolean>>({});
  const voiceOnRef = useRef(voiceOn); voiceOnRef.current = voiceOn;
  const speak = useCallback((t: string) => { if (voiceOnRef.current) voice.speak(t); }, [voice]);
  const { s, start, send } = useConversation(speak);
  const sendRef = useRef(send); sendRef.current = send;

  useEffect(() => {
    voice.onFinal = (t) => { setPartial(""); void sendRef.current(t); };
    voice.onPartial = setPartial;
    voice.onSpeaking = setSpeaking;
    voice.onListening = setListening;
    voice.onError = (e) => setVoiceErr(e);
  }, [voice]);

  const startCall = async () => {
    setInCall(true); setVoiceErr(undefined);
    await start("voice");
    if (voiceOn && !muted) voice.start().catch((e) => setVoiceErr(`Microphone/voice unavailable: ${e}. Use the chat box or the demo script.`));
  };
  const hangup = async () => { await voice.stop(); setInCall(false); };
  const toggleMute = async () => {
    if (!inCall) return setMuted((m) => !m);
    // mute = microphone only: the assistant keeps speaking
    if (listening) { await voice.stopListening(); setMuted(true); } else { setMuted(false); voice.start().catch((e) => setVoiceErr(String(e))); }
  };

  return (
    <div className="p-5 grid grid-cols-[360px_minmax(0,1fr)_380px] gap-5">
      <div className="space-y-3">
        <Phone inCall={inCall} listening={listening} speaking={speaking} busy={s.busy} partial={partial} voiceOn={voiceOn} muted={muted} messages={s.messages}
          onStart={startCall} onHangup={hangup} onSend={(t) => send(t)} onToggleMute={toggleMute} onToggleVoice={() => { setVoiceOn((v) => !v); voice.stopSpeaking(); }} />
        {voiceErr && <div className="text-[11px] text-[var(--color-warn)] px-2">{voiceErr}</div>}
        <div className="text-[10.5px] text-[var(--color-ink-3)] px-2 leading-relaxed">Voice: Azure AI Speech (real-time STT + DragonHD neural voice) with barge-in · short-lived token issued by the app · the caller is identified by ANI and verified with a security PIN (deterministic flow, the PIN is only compared as a hash).</div>
      </div>

      <div className="space-y-4 min-w-0">
        <Card title="Agentic brain · live execution" icon={BrainIcon}
          right={<div className="flex items-center gap-3 text-[11px]">
            {s.turn && <span className="text-[var(--color-ink-2)] tabular-nums">turn: {(Number(s.turn.latency_ms) / 1000).toFixed(1)} s · first reply {(Number(s.turn.ttft_ms) / 1000).toFixed(1)} s · {s.turn.steps} steps · €{Number(s.turn.cost_eur).toFixed(4)}</span>}
            {s.lastTraceId && <>
              <a target="_blank" className="text-[var(--color-accent)] inline-flex items-center gap-1" href={`${s.experimentUrl}/${String(s.lastTraceId).split("/").pop()}`}>MLflow trace <ExternalLink size={11} /></a>
              <span className="text-[var(--color-ink-3)]">Supervisor:</span>
              {[true, false].map((v) => <button key={String(v)} title={v ? "Approve reply" : "Reject reply"} aria-label={v ? "Approve reply" : "Reject reply"} onClick={() => { sendFeedback(s.lastTraceId!, v); setFb((f) => ({ ...f, [s.lastTraceId!]: v })); }}
                className={`p-1 rounded ${fb[s.lastTraceId!] === v ? (v ? "bg-[var(--color-ok)]/30" : "bg-[var(--color-crit)]/30") : "hover:bg-white/10"}`}>{v ? <ThumbsUp size={13} /> : <ThumbsDown size={13} />}</button>)}
            </>}
          </div>}>
          <Brain s={s} />
        </Card>
        <div className="grid grid-cols-2 gap-4">
          <InvoiceCard s={s} />
          <div className="space-y-4"><RouterCard s={s} /><RoutingCard s={s} /></div>
        </div>
        <Card title="Execution trace · steps, served models, latency and cost" icon={Activity}><Timeline steps={s.steps} /></Card>
      </div>

      <div className="space-y-4">
        <PerceptionCard s={s} />
        <CustomerCard s={s} />
        <CostCard s={s} />
        <LakebaseCard s={s} />
        <GuardrailsCard s={s} />
        {s.error && <div className="text-[12px] text-[var(--color-crit)]">{s.error}</div>}
      </div>
    </div>
  );
}
