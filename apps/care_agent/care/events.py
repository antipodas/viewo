"""Turn-scoped event bus. Every agent step emits events that are streamed to the UI (SSE)
and accumulated for observability (steps table, cost attribution)."""
from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Step:
    agent: str
    step_type: str          # llm | tool | rag | guardrail | registry | routing | auth
    step_name: str
    model_service: str | None = None
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    cost_eur: float = 0.0
    status: str = "ok"


@dataclass
class TurnContext:
    session_id: str
    turn_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    steps: list[Step] = field(default_factory=list)
    t0: float = field(default_factory=time.time)
    first_token_ms: int | None = None
    session_grant: str | None = field(default=None, repr=False)  # Lakebase row-level-security grant of the verified caller (never logged)

    def emit(self, type_: str, agent: str = "orchestrator", **data: Any) -> None:
        self.queue.put_nowait({"type": type_, "agent": agent, "t": round((time.time() - self.t0) * 1000), **data})

    def add_step(self, step: Step) -> None:
        self.steps.append(step)
        self.emit("step", agent=step.agent, step=step.__dict__,
                  totals={"cost_eur": round(self.cost, 6), "tokens": self.tokens, "steps": len(self.steps)})

    @property
    def cost(self) -> float:
        return sum(s.cost_eur for s in self.steps)

    @property
    def tokens(self) -> int:
        return sum(s.input_tokens + s.output_tokens for s in self.steps)
