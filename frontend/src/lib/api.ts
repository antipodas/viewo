export type AgentEvent = { type: string; agent?: string; t?: number; [k: string]: any };

export async function newSession(channel = "voice") {
  const r = await fetch("/api/session", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ channel }) });
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<{ session_id: string; greeting: string; caller_ani: string; experiment_url: string }>;
}

/** POST /api/chat and consume the Server-Sent Events stream of agent events. */
export async function sendMessage(sessionId: string, text: string, onEvent: (e: AgentEvent) => void) {
  const r = await fetch("/api/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ session_id: sessionId, text }) });
  if (!r.ok || !r.body) throw new Error(`chat failed: ${r.status}`);
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const chunk = buf.slice(0, i);
      buf = buf.slice(i + 2);
      for (const line of chunk.split("\n")) if (line.startsWith("data: ")) {
        try { onEvent(JSON.parse(line.slice(6))); } catch { /* ignore */ }
      }
    }
  }
}

export const getJSON = async <T,>(url: string): Promise<T> => {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
};

export const sendFeedback = (trace_id: string, value: boolean, comment?: string) =>
  fetch("/api/feedback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ trace_id, value, comment }) });

export const eur = (v: number | string | null | undefined, d = 2) =>
  v == null || isNaN(Number(v)) ? "—" : (Number(v) < 0 ? "-€" : "€") + Math.abs(Number(v)).toLocaleString("en-IE", { minimumFractionDigits: d, maximumFractionDigits: d });

export const num = (v: number | string | null | undefined) => (v == null || isNaN(Number(v)) ? "—" : Number(v).toLocaleString("en-IE"));

export type GenieAnswer = { conversation_id?: string; text?: string | null; sql?: string | null; description?: string | null; columns: string[]; rows: any[][]; error?: string };

export async function askGenie(question: string, conversation_id?: string): Promise<GenieAnswer> {
  const r = await fetch("/api/genie", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question, conversation_id }) });
  const j = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
  if (!r.ok) return { columns: [], rows: [], error: j.error ?? j.detail ?? `HTTP ${r.status}` };
  return j;
}
