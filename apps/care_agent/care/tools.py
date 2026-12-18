"""Tool layer: MCP tools (Viewo BSS·CRM·OSS server on Databricks Apps, backed by Lakebase) + AI Search RAG.

Tools are *discovered* dynamically from the MCP server (tools/list) and exposed to the agents as OpenAI-style
function specs. Each agent only sees the tools assigned to it in the Agent Registry (least privilege).

Row-level security: the MCP server returns a `session_grant` when the PIN is correct. It is kept on the turn context and attached
in code to every tool that takes it, removed from the specs the models see, and never written to traces or events — so a model
can neither read nor forge it, and any customer_id it passes other than the verified caller's returns nothing.
"""
from __future__ import annotations

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import mlflow
from databricks_mcp import DatabricksMCPClient
from mlflow.entities import SpanType

from . import config
from .events import Step, TurnContext
from .workspace import ws

_mcp: DatabricksMCPClient | None = None
_specs: dict[str, dict] = {}
_scoped: set[str] = set()  # tools that take a session_grant (row-level security)
GRANT = "session_grant"

KB_TOOL = {
    "type": "function",
    "function": {
        "name": "kb_search",
        "description": "Hybrid (semantic + keyword) search over the technical-support knowledge base (Smart Hub 6 manual and internal agent articles). "
                       "Returns chunks with their source and page.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "k": {"type": "integer", "default": 4}}, "required": ["query"]},
    },
}


def mcp_url() -> str:
    """The MCP endpoint. The bundle cannot resolve another app's URL, so unless VIEWO_MCP_URL is set the app is looked up by name."""
    if config.MCP_URL:
        return config.MCP_URL
    url = ws().apps.get(config.MCP_APP_NAME).url.rstrip("/")
    return (url if url.startswith("http") else f"https://{url}") + "/mcp"


def mcp() -> DatabricksMCPClient:
    global _mcp
    if _mcp is None:
        _mcp = DatabricksMCPClient(server_url=mcp_url(), workspace_client=ws())
    return _mcp


def _in_thread(fn, *args):
    """DatabricksMCPClient drives its own event loop (asyncio.run) → always run it off the app loop."""
    with ThreadPoolExecutor(max_workers=1) as ex:
        return ex.submit(fn, *args).result()


def discover_tools(force: bool = False) -> dict[str, dict]:
    """tools/list on the MCP server → OpenAI function specs (cached)."""
    global _specs
    if _specs and not force:
        return _specs
    specs = {}
    for t in _in_thread(mcp().list_tools):
        params = json.loads(json.dumps(t.inputSchema or {"type": "object", "properties": {}}))
        if params.get("properties", {}).pop(GRANT, None) is not None:
            _scoped.add(t.name)
            params["required"] = [r for r in params.get("required", []) if r != GRANT]
        specs[t.name] = {"type": "function", "function": {"name": t.name, "description": t.description or "", "parameters": params}}
    specs["kb_search"] = KB_TOOL
    _specs = specs
    return specs


def specs_for(names: list[str]) -> list[dict]:
    all_specs = discover_tools()
    return [all_specs[n] for n in names if n in all_specs]


def _kb_search(query: str, k: int = 4) -> dict:
    r = ws().vector_search_indexes.query_index(
        index_name=config.KB_INDEX, columns=["chunk_id", "chunk_to_retrieve", "page", "source_type", "source_uri"],
        query_text=query, num_results=int(k), query_type="HYBRID")
    cols = [c.name for c in r.manifest.columns]
    rows = [dict(zip(cols, row)) for row in (r.result.data_array or [])]
    for row in rows:  # section title is the first line of every chunk
        row["section"] = (row.get("chunk_to_retrieve") or "").split("\n", 1)[0][:90]
    return {"query": query, "results": rows}


def _call_sync(name: str, args: dict) -> Any:
    if name == "kb_search":
        return _kb_search(**args)
    res = mcp().call_tool(name, args)
    txt = "".join(getattr(c, "text", "") for c in (res.content or []))
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        return {"text": txt}


async def call_tool(ctx: TurnContext, agent: str, name: str, args: dict) -> Any:
    system = "AI Search" if name == "kb_search" else {"crm": "CRM", "bss": "BSS", "oss": "OSS"}.get(name.split("_")[0], "MCP")
    ctx.emit("tool_start", agent=agent, tool=name, system=system, args=args)
    t0 = time.time()
    with mlflow.start_span(name=f"{agent}.tool.{name}", span_type=SpanType.RETRIEVER if name == "kb_search" else SpanType.TOOL) as span:
        span.set_inputs(args)
        try:
            if not _specs:  # the scoped-tool list comes from tools/list
                await asyncio.to_thread(discover_tools)
            sent = {**args, GRANT: ctx.session_grant} if name in _scoped else args
            out = await asyncio.to_thread(_call_sync, name, sent)
            if isinstance(out, dict) and GRANT in out:  # crm_verify_identity: keep the grant in code, out of the trace
                ctx.session_grant = out.pop(GRANT)
                out["session_bound"] = True
            status = "ok"
        except Exception as e:
            out, status = {"error": str(e)[:400]}, "error"
        span.set_outputs(out)
    latency = int((time.time() - t0) * 1000)
    ctx.add_step(Step(agent, "rag" if name == "kb_search" else "tool", name, latency_ms=latency,
                      cost_eur=0.00012 if name == "kb_search" else 0.00003, status=status))
    ctx.emit("tool_end", agent=agent, tool=name, system=system, latency_ms=latency, status=status, preview=_preview(name, out),
             lakebase_ms=out.get("lakebase_ms") if isinstance(out, dict) else None)
    return out


def _preview(name: str, out: Any) -> Any:
    """Small, UI-friendly summary of a tool result."""
    if not isinstance(out, dict):
        return str(out)[:200]
    if name == "kb_search":
        return [{"chunk_id": r.get("chunk_id"), "section": r.get("section"), "score": r.get("score")} for r in out.get("results", [])]
    if name == "bss_get_invoices":
        return [{"id": i["invoice_id"], "period": i["billing_period"], "total": i["total_eur"]} for i in out.get("invoices", [])]
    if name == "oss_get_router_status":
        return {"model": out.get("model"), "firmware": out.get("firmware_version"), "wifi_led": out.get("wifi_led"), "fibre_led": out.get("fibre_led")}
    s = json.dumps(out, ensure_ascii=False, default=str)
    return s[:240] + ("…" if len(s) > 240 else "")
