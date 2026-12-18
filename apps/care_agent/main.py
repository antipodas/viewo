"""Viewo Telecom · Agentic Care — Databricks App (FastAPI backend + React frontend).

AI Runtime: the multi-agent system runs here and streams every reasoning step (Server-Sent Events) to the
"agentic brain" UI. Session memory and operational telemetry live in Lakebase; analytics in Unity Catalog.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta
from itertools import islice
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import mlflow
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from care import config, llm, registry, runtime, state, tools
from care.agents.orchestrator import Session, run_turn
from care.events import TurnContext
from care.workspace import sql, workspace_host, ws

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("care.app")
SESSIONS: dict[str, Session] = {}
STATIC = Path(__file__).parent / "static"
PREPARE_JOB_ID = os.getenv("VIEWO_PREPARE_JOB_ID", "")  # job viewo-demo-prepare (app resource, CAN_MANAGE_RUN)
# Presenters allowed to reset / load demo data (bundle: the deployer). Inside Databricks Apps the caller's identity comes from the
# X-Forwarded-Email header set by the Apps proxy; locally (no proxy) the controls stay open for development.
DEMO_ADMINS = {e.strip().lower() for e in os.getenv("VIEWO_DEMO_ADMINS", "").split(",") if e.strip()}
IN_DATABRICKS_APPS = bool(os.getenv("DATABRICKS_APP_PORT"))
LOCKS: dict[str, asyncio.Lock] = {}  # one turn at a time per conversation (two tabs / double submit must not interleave)
GREETING = "Hi, thanks for calling Viewo. I'm your virtual assistant and I'm happy to help. What can I do for you today?"


@asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(runtime.init)
    yield


app = FastAPI(title="Viewo Telecom · Agentic Care", lifespan=lifespan)


# ------------------------------------------------------------------------------- conversation
class NewSession(BaseModel):
    channel: str = "voice"
    caller_ani: str | None = None


class ChatIn(BaseModel):
    session_id: str
    text: str


@app.post("/api/session")
async def new_session(body: NewSession):
    sid = f"conv-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    s = Session(session_id=sid, channel=body.channel, caller_ani=body.caller_ani or config.DEMO_CALLER_ANI)
    s.messages.append({"role": "assistant", "content": GREETING})
    SESSIONS[sid] = s
    await asyncio.to_thread(state.save_session, s)
    return {"session_id": sid, "greeting": GREETING, "caller_ani": s.caller_ani, "channel": s.channel,
            "experiment_url": f"{workspace_host()}/ml/experiments/{config.MLFLOW_EXPERIMENT_ID}/traces"}


async def _session(sid: str) -> Session:
    s = SESSIONS.get(sid)
    if s is None:  # another instance or a restart: rehydrate short-term memory from Lakebase
        s = await asyncio.to_thread(state.load_session, sid)
        if s is None:
            raise HTTPException(404, "session not found")
        SESSIONS[sid] = s
    return s


@app.post("/api/chat")
async def chat(body: ChatIn):
    s = await _session(body.session_id)
    ctx = TurnContext(session_id=s.session_id)

    lock = LOCKS.setdefault(s.session_id, asyncio.Lock())

    async def stream():
        async with lock:
            task = asyncio.create_task(run_turn(ctx, s, body.text))
            while True:
                if task.done() and ctx.queue.empty():
                    break
                try:
                    ev = await asyncio.wait_for(ctx.queue.get(), timeout=0.25)
                    yield f"data: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
            exc = task.exception()
            if exc:
                log.exception("turn failed", exc_info=exc)
                yield f"data: {json.dumps({'type': 'error', 'error': str(exc)[:400]})}\n\n"
            asyncio.get_running_loop().run_in_executor(None, state.save_turn, ctx, s)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class Feedback(BaseModel):
    trace_id: str
    value: bool
    comment: str | None = None


@app.post("/api/feedback")
async def feedback(body: Feedback):
    """Human-in-the-loop: supervisor feedback attached to the MLflow trace (feeds the evaluation dataset)."""
    try:
        await asyncio.to_thread(mlflow.log_feedback, trace_id=body.trace_id, name="supervisor_approval", value=body.value,
                                rationale=body.comment or "", source=mlflow.entities.AssessmentSource(source_type="HUMAN", source_id="supervisor@viewo"))
        return {"ok": True}
    except Exception as e:
        return JSONResponse({"ok": False, "error": str(e)[:300]}, status_code=500)


# ------------------------------------------------------------------------------- evidence (governed volume files)
@app.get("/api/document-page")
async def document_page(path: str):
    """Rendered bill page (ai_parse_document imageOutputPath) streamed from the UC volume with the app's identity."""
    if not path.startswith(f"/Volumes/{config.CATALOG}/raw/artifacts/"):
        raise HTTPException(400, "path outside the artifacts volume")
    data = await asyncio.to_thread(lambda: ws().files.download(path).contents.read())
    return Response(content=data, media_type="image/png" if path.endswith(".png") else "image/jpeg", headers={"Cache-Control": "max-age=3600"})


# ------------------------------------------------------------------------------- voice
_speech_cache: dict = {}


@app.get("/api/speech/token")
async def speech_token():
    """Short-lived (10 min) Azure AI Speech token. The subscription key never reaches the browser."""
    if _speech_cache.get("exp", 0) > time.time():
        return _speech_cache["payload"]
    key, region = os.getenv("AZURE_SPEECH_KEY"), os.getenv("AZURE_SPEECH_REGION", "westeurope")
    if not key:
        key = base64.b64decode(ws().secrets.get_secret(config.SPEECH_SCOPE, "azure-speech-key").value).decode()
    async with httpx.AsyncClient(timeout=10) as c:
        r = await c.post(f"https://{region}.api.cognitive.microsoft.com/sts/v1.0/issueToken", headers={"Ocp-Apim-Subscription-Key": key})
        r.raise_for_status()
    payload = {"token": r.text, "region": region, "voice": os.getenv("AZURE_SPEECH_VOICE", "en-US-Ava:DragonHDLatestNeural"),
               "language": os.getenv("AZURE_SPEECH_STT_LANGUAGE", "en-IE")}
    _speech_cache.update(payload=payload, exp=time.time() + 540)
    return payload


# ------------------------------------------------------------------------------- Genie agent (natural-language analytics)
class GenieIn(BaseModel):
    question: str
    conversation_id: str | None = None


@app.post("/api/genie")
async def genie(body: GenieIn):
    """Ask the 'Care & Revenue Assurance' Genie agent; returns its answer text, the generated SQL and the result rows."""
    if not config.GENIE_SPACE_ID:
        raise HTTPException(503, "Genie space not configured")

    def _ask():
        w = ws()
        msg = (w.genie.create_message_and_wait(config.GENIE_SPACE_ID, body.conversation_id, body.question) if body.conversation_id
               else w.genie.start_conversation_and_wait(config.GENIE_SPACE_ID, body.question))
        out = {"conversation_id": msg.conversation_id, "message_id": msg.message_id, "status": str(msg.status), "text": None, "sql": None,
               "description": None, "columns": [], "rows": []}
        for a in msg.attachments or []:
            if a.text and a.text.content:
                out["text"] = a.text.content
            if a.query:
                out["sql"], out["description"] = a.query.query, a.query.description
                res = w.genie.get_message_attachment_query_result(config.GENIE_SPACE_ID, msg.conversation_id, msg.message_id, a.attachment_id)
                sr = res.statement_response
                if sr and sr.manifest and sr.result:
                    out["columns"] = [c.name for c in sr.manifest.schema.columns]
                    out["rows"] = (sr.result.data_array or [])[:50]
        return out

    try:
        return await asyncio.to_thread(_ask)
    except Exception as e:
        log.exception("genie failed")
        return JSONResponse({"error": str(e)[:400]}, status_code=500)


# ------------------------------------------------------------------------------- AI Factory
@app.get("/api/factory")
async def factory():
    def _load():
        w = ws()
        services = []
        for ms in w.ai_gateway.list_model_services(parent=f"schemas/{config.CATALOG}.ai"):
            full = w.ai_gateway.get_model_service(name=ms.name).as_dict()
            routing = (full.get("config") or {}).get("routing") or {}
            services.append({"name": ms.name.replace("model-services/", ""), "comment": full.get("comment"),
                             "destinations": [{"model": d.get("name"), "pct": d.get("traffic_percentage")} for d in routing.get("destinations", [])],
                             "fallbacks": [d.get("name") for d in (routing.get("fallback") or {}).get("destinations", [])],
                             "rate_limits": (full.get("config") or {}).get("rate_limits", []),
                             "inference_table": ((full.get("config") or {}).get("inference_table") or {}).get("table")})
        tool_rows = sql(f"SELECT * FROM {config.CATALOG}.ai.tool_registry ORDER BY system, tool_name")
        bench = []
        try:
            bench = sql(f"SELECT * FROM {config.CATALOG}.ai.model_benchmark ORDER BY use_case, quality_score DESC")
        except Exception:
            pass
        return {"agents": registry.AGENTS, "routing": registry.ROUTING, "model_services": services, "tools": tool_rows,
                "mcp": {"server": tools.mcp_url(), "discovered_tools": list(tools.discover_tools().keys())}, "kb_index": config.KB_INDEX,
                "benchmark": bench, "prices": [{"model": k, "in": v[0], "out": v[1]} for k, v in sorted(llm.PRICES.items())]}
    return await asyncio.to_thread(_load)


# ------------------------------------------------------------------------------- Governance & Observability
@app.get("/api/observability")
async def observability():
    def _load():
        c = config.CATALOG
        kpis = sql(f"""SELECT sum(interactions) interactions, round(sum(contained) * 100 / sum(interactions), 1) containment_pct,
                              round(sum(ai_cost_eur), 2) ai_cost_eur, round(sum(human_cost_avoided_eur), 0) cost_avoided_eur,
                              round(sum(ai_cost_eur) / sum(interactions), 4) cost_per_interaction_eur, round(sum(refunded_eur), 2) refunded_eur,
                              sum(truck_rolls_avoided) truck_rolls_avoided, round(avg(csat), 2) csat
                       FROM {c}.observability.ai_kpis_daily WHERE day >= current_date() - INTERVAL 30 DAYS""")
        by_agent = sql(f"""SELECT agent, round(sum(cost_eur), 2) cost_eur, sum(input_tokens + output_tokens) tokens, round(avg(p50_latency_ms)) p50_latency_ms
                           FROM {c}.observability.ai_steps_daily WHERE day >= current_date() - INTERVAL 30 DAYS GROUP BY 1 ORDER BY cost_eur DESC""")
        live = state.recent_activity()
        return {"kpis": kpis[0] if kpis else {}, "cost_by_agent": by_agent, **live,
                "links": {"experiment": f"{workspace_host()}/ml/experiments/{config.MLFLOW_EXPERIMENT_ID}/traces",
                          "dashboard": os.getenv("VIEWO_DASHBOARD_URL", ""),
                          "genie": f"{workspace_host()}/genie/rooms/{config.GENIE_SPACE_ID}" if config.GENIE_SPACE_ID else "",
                          "gateway": f"{workspace_host()}/ml/ai-gateway"}}
    return await asyncio.to_thread(_load)


# ------------------------------------------------------------------------------- Demo control (reset + prepare the data for the demo day)
class PrepareIn(BaseModel):
    anchor: str | None = None  # YYYY-MM-DD; default today in Ireland


def _today() -> date:
    return datetime.now(ZoneInfo("Europe/Dublin")).date()


def _run_view(r) -> dict:
    st = r.state
    return {"run_id": r.run_id, "url": r.run_page_url, "start": r.start_time, "end": r.end_time or None,
            "state": st.life_cycle_state.value if st and st.life_cycle_state else None,
            "result": st.result_state.value if st and st.result_state else None, "message": st.state_message if st else None,
            "anchor": next((p.value for p in r.job_parameters or [] if p.name == "anchor"), None) or None,
            "tasks": [{"key": t.task_key, "state": t.state.life_cycle_state.value if t.state and t.state.life_cycle_state else None,
                       "result": t.state.result_state.value if t.state and t.state.result_state else None} for t in r.tasks or []]}


def demo_presenter(request: Request) -> str:
    """Authorisation for the destructive demo controls: the caller must be a listed presenter."""
    email = (request.headers.get("x-forwarded-email") or "").strip().lower()
    if not IN_DATABRICKS_APPS:
        return email or "local-dev"
    if email and email in DEMO_ADMINS:
        return email
    raise HTTPException(403, "Demo controls are restricted to the presenters listed in VIEWO_DEMO_ADMINS")


def _can_control(request: Request) -> bool:
    try:
        demo_presenter(request)
        return True
    except HTTPException:
        return False


def _reset() -> dict:
    SESSIONS.clear()
    return {"bss_ops": tools._call_sync("ops_reset_demo", {}), "agent_state": state.reset_demo()}


@app.get("/api/demo/status")
async def demo_status(request: Request):
    can_control = _can_control(request)

    def _load():
        today = _today()
        out: dict = {"today": today.isoformat(), "expected_failure_day": (today - timedelta(days=1)).isoformat(), "job_id": PREPARE_JOB_ID,
                     "can_control": can_control}
        try:
            ops = tools._call_sync("ops_demo_state", {})
            out.update(golden_router=ops.get("golden_router"), bss_ops=ops.get("writes"), reset_enabled=ops.get("reset_enabled"),
                       lakebase_ms=ops.get("lakebase_ms"))
        except Exception as e:
            out["error"] = f"MCP: {str(e)[:200]}"
        try:
            out["agent_state"] = state.demo_counts()
        except Exception as e:
            out["error"] = f"Lakebase: {str(e)[:200]}"
        failure = str((out.get("golden_router") or {}).get("wifi_failure_ts") or "")[:10]
        out["data_failure_day"] = failure or None
        out["data_ready"] = failure == out["expected_failure_day"]
        if PREPARE_JOB_ID:
            try:
                out["runs"] = [_run_view(ws().jobs.get_run(r.run_id)) for r in islice(ws().jobs.list_runs(job_id=int(PREPARE_JOB_ID), limit=3), 3)]
            except Exception as e:
                out["runs_error"] = str(e)[:200]
        return out
    return await asyncio.to_thread(_load)


@app.post("/api/demo/reset")
async def demo_reset(who: str = Depends(demo_presenter)):
    """Start from zero: claims, tickets and remote actions (MCP app's schema) + sessions and live conversations (this app's schema)."""
    try:
        out = await asyncio.to_thread(_reset)
        log.info("AUDIT demo_reset by=%s result=%s", who, json.dumps(out, default=str))
        return {"ok": True, **out}
    except Exception as e:
        log.exception("demo reset failed")
        return JSONResponse({"ok": False, "error": str(e)[:400]}, status_code=500)


@app.post("/api/demo/prepare")
async def demo_prepare(body: PrepareIn, who: str = Depends(demo_presenter)):
    """Reset + re-anchor the network data to the demo day (job viewo-demo-prepare, ~4–5 min)."""
    if not PREPARE_JOB_ID:
        raise HTTPException(503, "VIEWO_PREPARE_JOB_ID not configured")
    try:
        anchor = date.fromisoformat(body.anchor) if body.anchor else _today()
    except ValueError:
        raise HTTPException(400, "anchor must be YYYY-MM-DD")
    try:
        reset = await asyncio.to_thread(_reset)
        run = await asyncio.to_thread(lambda: ws().jobs.run_now(job_id=int(PREPARE_JOB_ID), job_parameters={"anchor": anchor.isoformat()}))
        log.info("AUDIT demo_prepare by=%s anchor=%s run_id=%s reset=%s", who, anchor, run.run_id, json.dumps(reset, default=str))
        return {"ok": True, "run_id": run.run_id, "anchor": anchor.isoformat(), **reset}
    except Exception as e:
        log.exception("demo prepare failed")
        return JSONResponse({"ok": False, "error": str(e)[:400]}, status_code=500)


@app.get("/api/demo/run/{run_id}")
async def demo_run(run_id: int):
    return await asyncio.to_thread(lambda: _run_view(ws().jobs.get_run(run_id)))


# ------------------------------------------------------------------------------- Architecture (live inventory of what is deployed)
@app.get("/api/architecture")
async def architecture():
    def _load():
        c, out = config.CATALOG, {"catalog": config.CATALOG, "host": workspace_host()}
        checks = {
            "model_services": lambda: [m.name.replace("model-services/", "") for m in ws().ai_gateway.list_model_services(parent=f"schemas/{c}.ai")],
            "mcp_tools": lambda: sorted(tools.discover_tools().keys()),
            "kb_index_rows": lambda: ws().vector_search_indexes.get_index(index_name=config.KB_INDEX).status.indexed_row_count,
            "lakebase": lambda: tools._call_sync("health", {}),
            "agent_state": state.demo_counts,
        }
        for k, fn in checks.items():
            try:
                out[k] = fn()
            except Exception as e:
                out[k] = {"error": str(e)[:160]}
        out["links"] = {"experiment": f"{workspace_host()}/ml/experiments/{config.MLFLOW_EXPERIMENT_ID}/traces",
                        "genie": f"{workspace_host()}/genie/rooms/{config.GENIE_SPACE_ID}" if config.GENIE_SPACE_ID else "",
                        "catalog": f"{workspace_host()}/explore/data/{c}", "gateway": f"{workspace_host()}/ml/ai-gateway",
                        "dashboard": os.getenv("VIEWO_DASHBOARD_URL", ""),
                        "prepare_job": f"{workspace_host()}/jobs/{PREPARE_JOB_ID}" if PREPARE_JOB_ID else ""}
        return out
    return await asyncio.to_thread(_load)


@app.get("/api/health")
async def health():
    return {"status": "ok", "sessions_in_memory": len(SESSIONS)}


# ------------------------------------------------------------------------------- frontend
if STATIC.exists():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

    @app.get("/{path:path}")
    async def spa(path: str):
        f = STATIC / path
        return FileResponse(f if path and f.is_file() else STATIC / "index.html")
