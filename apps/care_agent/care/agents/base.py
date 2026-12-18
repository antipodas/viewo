"""Shared agent mechanics: an agentic tool-calling loop over MCP tools."""
from __future__ import annotations

import asyncio
import json

from .. import config, llm, tools
from ..events import TurnContext


async def tool_loop(ctx: TurnContext, *, agent: str, system: str, user: str, tool_names: list[str],
                    max_iter: int = config.MAX_TOOL_ITERATIONS, done=None) -> dict[str, list]:
    """The planner model decides which tools to call (in parallel) until it answers DONE.
    Returns every tool result grouped by tool name."""
    specs = tools.specs_for(tool_names)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    results: dict[str, list] = {}
    for i in range(max_iter):
        res = await llm.chat(ctx, agent=agent, step_name=f"plan_tools#{i + 1}", service_key="planner", messages=messages,
                             tools=specs, max_tokens=700, use_case="tool_planning")
        if not res.tool_calls:
            break
        ctx.emit("plan", agent=agent, iteration=i + 1, tools=[{"name": t["name"], "args": t["arguments"]} for t in res.tool_calls])
        messages.append({"role": "assistant", "content": res.text or None,
                         "tool_calls": [{"id": t["id"], "type": "function",
                                         "function": {"name": t["name"], "arguments": json.dumps(t["arguments"], ensure_ascii=False)}}
                                        for t in res.tool_calls]})
        outs = await asyncio.gather(*(tools.call_tool(ctx, agent, t["name"], t["arguments"]) if t["name"] in tool_names
                                      else _not_assigned(t["name"]) for t in res.tool_calls))
        for t, out in zip(res.tool_calls, outs):
            results.setdefault(t["name"], []).append({"args": t["arguments"], "result": out})
            messages.append({"role": "tool", "tool_call_id": t["id"], "content": json.dumps(out, ensure_ascii=False, default=str)[:12000]})
        if done and done(results):  # evidence complete → skip the extra "LISTO" round-trip
            ctx.emit("plan_complete", agent=agent, iterations=i + 1)
            break
    return results


async def _not_assigned(name: str) -> dict:
    """Least privilege in code, not only in the prompt: a tool the model names but the Agent Registry does not assign is never called
    (e.g. the supervisor tools ops_recent_activity / ops_reset_demo exposed by the same MCP server)."""
    return {"error": f"tool '{name}' is not assigned to this agent"}


def first(results: dict[str, list], name: str, **match) -> dict | None:
    for r in results.get(name, []):
        if all(r["args"].get(k) == v for k, v in match.items()):
            return r["result"]
    return None
