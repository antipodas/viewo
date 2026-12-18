# The agents in depth · orchestrator, specialists, MCP tools and Unity AI Gateway

> Technical deep dive that explains **from scratch** how the multi-agent system decides, acts and stays inside its rules,
> without assuming the reader knows LangGraph, MCP or AI Gateway. Extends §8-§11 of [FULL_EXPLANATION.md](FULL_EXPLANATION.md).
>
> Each concept has three levels: 🟢 **intuition** · 🔵 **how it really works** · 🟣 **how it is used in this project**.

---

## Index

1. [Why several agents and not one](#1-why-several-agents-and-not-one)
2. [A turn, node by node](#2-a-turn-node-by-node)
3. [Perception: understanding without answering](#3-perception)
4. [Identity: deterministic, never an LLM decision](#4-identity)
5. [Discovery: the Agent Registry and A2A agent cards](#5-discovery)
6. [Dispatch: parallel agents and progressive response](#6-dispatch-and-progressive-response)
7. [The specialist pattern: planner → completeness check → specialist](#7-the-specialist-pattern)
8. [Billing agent](#8-billing-agent)
9. [Tech Support agent and consented actions](#9-tech-support-agent)
10. [MCP: the tool layer](#10-mcp-the-tool-layer)
11. [Unity AI Gateway: routing v2, fallbacks, rate limits, policies](#11-unity-ai-gateway)
12. [Cost and latency, measured](#12-cost-and-latency)
13. [Memory and state](#13-memory-and-state)
14. [How it is tested](#14-how-it-is-tested)
15. [Glossary](#15-glossary)

---

## 1. Why several agents and not one

🟢 **Intuition.** One person who knows billing, networks and customer service perfectly doesn't exist; a team with a
coordinator does. Each specialist gets only the tools and the instructions it needs, so it is simpler, cheaper and easier to
check.

🔵 **How it really works.** A single ReAct agent with all 16 tools must choose among everything every time, mixes concerns in
one prompt, and makes it hard to say *which part* failed. Splitting into an orchestrator and specialists gives: smaller
prompts, a model per job (cheap/fast for conversation, stronger for numeric reasoning), parallelism, and clear ownership
(BSS AI owns the Billing agent, OSS AI owns Tech Support · see `owner` in the registry).

🟣 **In this project.** Orchestrator (conversation, identity, coordination) + Billing AI Agent + Technical Support AI Agent; a
fourth, the Sales & Retention agent, is registered as `staging` and therefore never dispatched · showing how a new agent enters
the system without code changes. Decision [D11](DECISIONS.md).

---

## 2. A turn, node by node

`apps/care_agent/care/agents/orchestrator.py` builds a LangGraph `StateGraph` (compiled once as `GRAPH`):

```
            ┌──────────────► execute_action ───────────────┐
            │  (pending action + consent value)            │
perceive ───┼──► authenticate ──► discover_agents ──► dispatch ──► compose ──► END
            │        └─(not verified / no intents)──────────────► compose
            └──► compose  (blocked by a gateway policy · small talk · nothing actionable)
```

| Node | Kind | Does | Emits (SSE) |
|---|---|---|---|
| `perceive` | agentic (LLM) | intents, sentiment, PIN, consent, language → JSON | `perception` |
| `route_after_perceive` | **deterministic** | blocked → compose; **not verified → authenticate**; pending action + consent → execute_action; intents → discover; else compose | - |
| `authenticate` | **deterministic** | DNI hash lookup, PIN hash check, profile | `node`, `auth`, `customer` |
| `route_after_auth` | deterministic | verified + intents → discover, else compose | - |
| `discover_agents` | deterministic | registry lookup by intent | `discovery` |
| `dispatch` | orchestration | interim message, parallel agents, progressive partial reply | `assistant_interim`, `a2a`, agent events |
| `execute_action` | deterministic gate + tools | consent guardrail, remote action, ticket | `guardrail`, `action`, `artifact` |
| `compose` | agentic (LLM) | one spoken reply; PII masked | `prompt`, `guardrail` |

The graph state (`GraphState`) only lives for one turn; the **`Session`** (dataclass) is the memory across turns and is passed in
the LangGraph `config["configurable"]` together with the `TurnContext` (event bus + step log).

---

## 3. Perception

🟢 **Intuition.** Before answering, listen: what does the customer want (maybe several things), how do they feel, did they
say their PIN, did they just say "yes"?

🔵 **How it really works.** A classification call that returns JSON. The trap: if you give the classifier the conversation as
chat messages, it starts *answering* the customer. So the transcript is passed **as data** inside one user message ("PREVIOUS
TRANSCRIPT … LAST CUSTOMER MESSAGE TO ANALYSE … Return only the JSON").

🟣 **In this project.** Prompt `orchestrator_perceive` (`care/prompts.py`) with a closed list of 16 intents, sentiment label +
score + emotion, `security_pin` (spoken digits → "4817"), `consent` (true/false/null relative to the action proposed in the
previous turn · the pending action is appended to the input), `language`. `max_tokens=400`, thinking disabled (latency).
Robustness: `llm.parse_json` extracts the first balanced JSON object even inside prose or a markdown fence; on failure one retry
with a stricter instruction; on a second failure a neutral `other` intent. Each intent gets a `domain` from the registry.

---

## 4. Identity

🟢 **Intuition.** The bank clerk checks your ID with a machine, not by "feeling" that you look honest.

🔵 **How it really works.** Identification (who is probably calling: the phone number) and verification (prove it: a secret) are
two steps. Verification must be deterministic and must not expose the secret to any component that doesn't need it.

🟣 **In this project.** Step 1 · the caller is unknown (the calling number is never used to identify or name them): `compose`
asks for the DNI; `national_id_from()` takes perception's value or a regex over the transcript and validates the control letter in
code; `crm_identify_by_national_id(dni)` (MCP) re-validates it, hashes it with SHA-256 and looks up `national_id_hash` in Lakebase,
returning only `customer_id, first_name, segment, value_tier` (enough to greet, not to disclose). Step 2 · with a PIN → `crm_verify_identity(customer_id, pin)`: the **MCP server** hashes
`customer_id:pin` with SHA-256 and compares with `pin_hash` in Lakebase; it returns `verified: true/false`. Only then
`crm_get_customer_profile`. Until `verified`, `route_after_perceive` *always* goes to `authenticate` and `compose` is instructed to
ask for (or re-ask) the PIN · tested in `tests/test_orchestrator.py::test_unverified_customer_always_goes_to_authentication`.
Intents expressed before verification are kept in `pending_intents` and worked on right after verification, so the customer
never repeats themselves.

---

## 5. Discovery

🟢 **Intuition.** The coordinator looks at the staff board to see who handles "bills" today, instead of having names hard-coded.

🔵 **How it really works.** An **agent card** (Agent2Agent style) describes an agent: name, version, skills, input/output modes,
capabilities. A registry of cards lets an orchestrator discover agents by capability and lets governance see versions and
status.

🟣 **In this project.** `viewo_care.ai.agent_registry` (`sql/10_ai_factory_registries.sql`) · one row per agent version with
`skills`, `handles_intents`, `planner_model_service`, `specialist_model_service`, `tools`, `knowledge_sources`, `guardrails`,
`status` and the A2A card JSON. `care/registry.py` loads it at startup (fallback list if UC is unavailable) and
`discover(intents)` returns **production** agents whose `handles_intents` intersect the turn's intents. The registry is shown in
the *AI Factory* tab, card by card.

---

## 6. Dispatch and progressive response

🟢 **Intuition.** On the phone, silence feels like a dropped call. Tell the customer what you're doing, and tell them the first
answer as soon as you have it.

🔵 **How it really works.** Run independent work concurrently and stream partial results. The cost is orchestration complexity:
the second part of the answer must not repeat the first.

🟣 **In this project.** `dispatch`:
1. emits an interim sentence immediately (1.7 s into turn 2), naming both topics ("…why your latest bill is higher and the
   problem with your WiFi at the same time");
2. groups pending intents by agent and starts one `asyncio` task per agent (`billing.run`, `tech_support.run`);
3. iterates `asyncio.as_completed`: the **first** result is composed as a *partial* reply (≤ 60 words, "I'll tell you about the
   other topic in a moment") and spoken while the other agent keeps working;
4. the final `compose` receives `already_said_this_turn` and is told not to greet again or repeat, and to end with the consent
   question if an action is pending.
Agent exceptions are caught and turned into an honest "I couldn't complete this part right now". Decision [D16](DECISIONS.md).

---

## 7. The specialist pattern

🟢 **Intuition.** A junior collects the papers, a checklist makes sure nothing is missing, and only then the expert reads the
complete file once.

🔵 **How it really works.** Letting one strong model gather data with tools *and* reason is expensive (many long calls) and risky
(it may reason with gaps). Splitting it: a cheap model plans tool calls; code verifies completeness; a stronger model reasons
once over a complete, compact case file.

🟣 **In this project.** `agents/base.py::tool_loop` · up to `MAX_TOOL_ITERATIONS = 4` rounds on `agent_planner_llm` (Haiku 5.5):
each round the model returns tool calls, which are executed **in parallel** (`asyncio.gather`), appended as tool messages
(truncated to 12,000 chars) and fed back; the loop stops when the model stops calling tools or when a `done(results)` predicate
says the evidence is complete (saving the extra "DONE" round-trip). Then each agent runs its **deterministic completeness check**
and fetches what is missing directly. Decision [D12](DECISIONS.md).

---

## 8. Billing agent

`apps/care_agent/care/agents/billing.py` · tools `bss_get_invoices, bss_get_invoice_lines, bss_get_call_detail_records,
bss_get_price_changes, bss_get_tariff_plan` (+ write `bss_create_billing_claim`).

1. **Plan** (`billing_planner` prompt): fetch last 2-3 invoices, lines of latest + previous, charged CDRs of the latest period,
   price changes, tariff · in parallel; answer `DONE`.
2. **Completeness check**: ≥ 2 invoices; lines for both; CDRs for the latest period; price changes; tariff. Missing calls are made
   directly and the list is emitted as `completeness_check`.
3. **Case file**: customer (id, CRM name, plan), invoice headers (without citations/pages), lines per invoice, charged CDRs,
   price changes, tariff. ≈ 831 tokens for the golden case (benchmark).
4. **Specialist** (`billing_specialist` prompt → `billing_reasoning_llm`, `max_tokens=8000`, thinking off by default via
   `VIEWO_BILLING_THINKING=off`): JSON with `summary`, `comparison`, `differences[]` (category `price_change | legitimate_usage |
   wrong_charge | promotion | other`, `legitimate`, evidence), `wrong_charges[]` (invoice, CDR, line, amounts ex/inc VAT, reason),
   ≤ 3 `data_quality_alerts`, `customer_explanation`. VAT 23 %, cents rounding, "never invent data".
5. **Guardrail + action**: for each wrong charge `check_claim` (evidence = `cdr_id` or reason, amount > 0 → ALLOW; > €50 →
   `requires_human_approval`) → `bss_create_billing_claim` (the MCP server applies the €50 rule again and sets
   `approved_auto_refund` or `pending_human_approval`).
6. **Artifact**: latest/previous invoice, differences, wrong charges, alerts, claims and **highlights** · `_highlights` maps the
   `citation_ids` of `usage_eur` and of each out-of-bundle call to bounding boxes on the rendered page images.

Measured on the golden case: difference +€2.53 correct, wrong charge `CDR-GOLD-000001` €0.55 found, CPI rise explained, holder
mismatch flagged, claim auto-approved · on every model in the benchmark.

---

## 9. Tech Support agent

`apps/care_agent/care/agents/tech_support.py` · tools `oss_get_router_status, oss_check_network_incidents, oss_get_known_issues,
kb_search` (+ writes `oss_remote_reboot_router`, `oss_open_tech_ticket`).

1. **Plan** (`tech_planner`): status + incidents + known issues + a `kb_search` describing the symptom · in parallel.
2. **Completeness check**: router status; incidents; known issues **for the router's actual firmware** (from telemetry, not
   the provisioned version); a KB query built from the symptom and LEDs if none was made.
3. **RAG**: chunks de-duplicated by `chunk_id`, emitted as a `rag` event (section, source, page, score).
4. **Specialist** (`tech_specialist` → `wifi_support_llm`, `max_tokens=1500`): `diagnosis`, `root_cause`, `mass_outage`,
   `since`, `recommended_action {type: remote_reboot | manual_steps | engineer_visit | none, requires_consent, success_rate}`,
   ≤ 4 `customer_steps`, `citations` to chunks. Rules: steps must come from the documentation; prefer remote actions; factory
   reset only as last resort with a warning.
5. **Pending action**: if the recommendation is `remote_reboot`, the agent returns `pending_action`; the orchestrator stores it in
   the session and asks for consent. **Nothing is executed in this turn.**
6. **Next turn** · `execute_action`: `check_consent(consent is True)`; on HOLD → "the customer did not authorise"; on ALLOW →
   `oss_remote_reboot_router(router_serial, conversation_id)` → re-read status with the `conversation_id` (the MCP server
   overlays the reboot only for that conversation → WiFi green) → `oss_open_tech_ticket(status = resolved | escalated_l2)`.

Decision [D17](DECISIONS.md) explains the conversation-scoped side effects (repeatable demos, no cross-conversation leakage).

---

## 10. MCP: the tool layer

🟢 **Intuition.** USB for AI: any agent that speaks the protocol can use any tool server, and the server owner decides what
is exposed.

🔵 **How it really works.** The Model Context Protocol defines `tools/list` (name, description, JSON schema of inputs) and
`tools/call`. Streamable HTTP is the transport for remote servers; *stateless* mode lets any worker answer any request.

🟣 **In this project.**
- **Server** (`apps/bss_oss_mcp/server.py`): `FastMCP("viewo-bss-oss", stateless_http=True, json_response=True)`, 16 tools
  defined with `@mcp.tool()` (type hints → JSON schema, docstring → description), served by uvicorn with 4 workers. Reads from
  `serving.*`, writes to `bss_ops.*`, every result with `lakebase_ms`. A thread warms the Lakebase pool in every worker so the
  first lookup is not a cold start.
- **Client** (`care/tools.py`): `DatabricksMCPClient(server_url=…/mcp, workspace_client=ws())` authenticates as the agent app's
  service principal (app resource `mcp-server` with `CAN_USE`). `discover_tools()` converts the MCP tool list into OpenAI
  function specs (cached); `specs_for(names)` gives each agent **only its tools** and `tool_loop` refuses any other name the
  model returns (`_not_assigned`, unit-tested) · least privilege in code: the supervisor tools `ops_recent_activity`,
  `ops_demo_state` and `ops_reset_demo` (Demo control tab) are assigned to no agent. Calls run in a worker thread (the client drives its own event loop), each
  wrapped in an MLflow span (`TOOL`, or `RETRIEVER` for `kb_search`) and recorded as a step.
- `kb_search` is a local tool (AI Search SDK) exposed with the same function-spec shape.

Decision [D15](DECISIONS.md).

---

## 11. Unity AI Gateway

🟢 **Intuition.** The agents order "a billing analysis" from a counter; the counter decides which kitchen cooks it, has a
backup kitchen if one is closed, limits how many orders each customer can place per minute, refuses suspicious orders and keeps
every receipt.

🔵 **How it really works.** A **model service** is a governed endpoint (a UC securable) with a routing config: weighted
destinations (traffic split) and ordered fallbacks, rate limits (per service / per user, requests and tokens per minute),
inference logging to a Delta table, and attached **service policies** evaluated on each request (built-in ones such as
Jailbreak, or custom UC SQL functions returning ALLOW/DENY). It is called with the OpenAI-compatible API, so the client is a
standard SDK.

🟣 **In this project.**
- **Client** (`care/llm.py`): `AsyncOpenAI(base_url=<host>/ai-gateway/mlflow/v1, api_key=<OAuth token>)`,
  `model = "viewo_care.ai.<service>"`. Per call: request tags header (`agent`, `use_case`, `session`, `app`), thinking disabled
  on latency-critical steps (with model-specific fallbacks for the thinking contract), no `temperature` (several frontier models
  reject sampling parameters), raw response kept to read the **served model**, usage and `databricks_service_policy`. Each call
  is an MLflow `CHAT_MODEL` span and a step (`model_service`, `served_model`, tokens, latency, € estimate, status).
- **Routing table** (`gateway/render_model_services.py` → `resources/04_ai_gateway.yml`):

| Service | Destinations | Fallbacks | Why (v2, 2026-10-20) |
|---|---|---|---|
| `intent_llm` | Haiku 5.5 100 % | Sonnet 4.6 → gpt-oss-120b | perception; carries the Jailbreak policy |
| `orchestrator_llm` | Haiku 5.5 100 % | Sonnet 4.6 → gpt-oss-120b | spoken replies; voice turns need < 2-3 s |
| `agent_planner_llm` | Haiku 5.5 100 % | Sonnet 4.6 | cheap, reliable tool calling |
| `billing_reasoning_llm` | Sonnet 5.5 80 % · gpt-oss-120b 20 % | Opus 5.5 → Sonnet 4.6 | all correct on golden case; Sonnet best Claude on the judge at 0.44× Opus cost, 2× speed; gpt-oss 1/20 cost → challenger until more ground truth |
| `wifi_support_llm` | Haiku 5.5 70 % · Llama 4 Maverick 30 % | GPT-5.4 mini → gpt-oss-120b | Maverick matched root cause at 2.8 s → canary 10 % → 30 % |

- **Rate limits** per service (QPM, TPM) and per user (QPM); **inference tables** `observability.<service>_payload`; `EXECUTE`
  granted only to the agent app SP.
- **Policies**: built-in Jailbreak on `intent_llm` (perception only; evaluator `claude-sonnet-5` chosen over Haiku 5.5 and gpt-oss-120b by a labelled probe); `viewo_care.ai.policy_require_registered_agent` on
  `billing_reasoning_llm` (DENY unless the request tag `agent` is a registered agent or `benchmark`; fail-closed);
  `policy_block_prompt_extraction` available. Attached by `scripts/attach_service_policies.py` · see
  [`evidence/history/first_deployment_2026-10-20/gateway_policies.md`](../evidence/history/first_deployment_2026-10-20/gateway_policies.md). On DENY the orchestrator answers with a fixed safe reply and
  the event shows `Unity AI Gateway · service policy · DENY`.
- **Changing a model**: edit the table, `python gateway/render_model_services.py`, `databricks bundle deploy`. No agent code
  changes; the UI's *AI Factory* tab reads the live config from the gateway API.

---

## 12. Cost and latency

| Turn | Latency | First output | Steps | Tokens | AI cost | Models served |
|---|---|---|---|---|---|---|
| 1 · problem stated | 4.8 s | 2.5 s | 3 | 1,872 | €0.0029 | orchestrator → Haiku ×2 |
| 2 · PIN → both agents | 23.4 s | 1.2 s (interim 1.7 s, tech result 11.5 s) | 25 | 24,874 | €0.0627 | orchestrator Haiku ×3, planner Haiku ×4, wifi Haiku ×1, billing **Sonnet 5.5** ×1 |
| 3 · consent → reboot | 3.3 s | 1.2 s | 6 | 2,959 | €0.0034 | orchestrator Haiku ×2 |
| **Call** | | | 34 | 29,705 | **€0.069** | |

- Cost = tokens × `ai.model_prices` for the **served** model (canonicalised from the gateway response, e.g.
  `eu.anthropic.claude-…` → `claude-…`). An estimate; production would use `system.ai_gateway.usage`.
- The billing specialist dominates turn 2; routing v2 (Opus → Sonnet) cut turn 2 from 29.6 s to 23.4 s.
- With both gateway service policies attached the same call measures 4.8 s / 15.9 s / 7.2 s and €0.052: the Jailbreak judge adds
  ≈ 1.2 s to every guarded call (p50 1,377 → 2,555 ms). Since 2026-10-21 only perception is guarded (`intent_llm`): composition is
  back to ≈ 1.6 s p50 (B12, `evidence/history/first_deployment_2026-10-20/gateway_policies.md` §7)
  ([`evidence/history/first_deployment_2026-10-20/e2e_conversation_with_policies.md`](../evidence/history/first_deployment_2026-10-20/e2e_conversation_with_policies.md), [`evidence/history/first_deployment_2026-10-20/gateway_policies.md`](../evidence/history/first_deployment_2026-10-20/gateway_policies.md) §6).
- Lakebase lookups add single-digit ms each (median 7 ms in the measured golden call); MCP adds a network hop per call (much less in-region than from a laptop).

---

## 13. Memory and state

- **Short-term memory**: the whole `Session` (messages, verification, pending intents/action, results, totals, trace ids) as
  JSONB in `agent_state.sessions`, saved after every turn (`state.save_turn`, run in the background after the SSE stream ends;
  failures are logged and never break the call). `_session()` rehydrates it on any instance. Decision [D9](DECISIONS.md).
- **Prompt context** (`_compose`): the rules and the per-reply instruction (partial reply, continue without repeating, ask for the
  PIN) go in the **system** message; the last 6 messages follow; the **last** message carries only the case data as JSON (public
  profile, verification, sentiment, language, intents, agent briefs, pending action, already said this turn). Instructions sent as
  a "user" turn looked like a prompt injection to the gateway Jailbreak policy (2/7 false positives), and dropping the data message
  made the model repeat the interim reply · see [`evidence/history/first_deployment_2026-10-20/gateway_policies.md`](../evidence/history/first_deployment_2026-10-20/gateway_policies.md) §4. If a policy
  blocks the compose call, a fixed safe reply is spoken instead of the gateway's message. Claim references and amounts arrive
  already spelled for voice (`reference_last4_spoken`, `*_spoken`, computed in code) and the partial reply never sees the pending
  action, so consent is asked once, at the end. The full session is **never** put into a trace.
- **Operational telemetry**: per-step rows and per-conversation KPIs (contained = every domain seen was resolved by its agent;
  human cost avoided by channel) · the live half of the dashboard.

---

## 14. How it is tested

| Level | What | Where |
|---|---|---|
| Unit (no network) | routing of the graph (unverified, policy block, consent only with pending action, discovery), session round-trip, guardrails (claims, consent, PII), JSON parsing, served-model canonicalisation, cost, thinking-contract retries across routed models, golden-case data | `tests/` (29 tests) |
| End-to-end | golden 4-turn call (DNI, then PIN) on the deployed app, with Lakebase writes | `tools/remote_test.py --evidence` |
| Adversarial traffic | 7 scenarios / 14 turns | `tools/traffic.py` |
| Model choice | 9 model × use-case combinations | `notebooks/01_benchmark_models.py` |
| Production quality | judges + trace-aware scorers + calibration, daily | `notebooks/02_evaluate_agents.py`, [EVALUATION_IN_DEPTH.md](EVALUATION_IN_DEPTH.md) |

---

## 15. Glossary

| Term | Meaning |
|---|---|
| **LangGraph** | Library to build agent workflows as graphs of nodes with conditional edges |
| **Node / edge** | A step of the graph / the rule that picks the next step |
| **Planner model** | Cheap model that only decides which tools to call |
| **Specialist model** | Stronger model that reasons once over the complete case file |
| **Case file / dossier** | Compact JSON with all the evidence a specialist needs |
| **Tool call** | Structured request from a model to run a function with arguments |
| **MCP** | Model Context Protocol (`tools/list`, `tools/call`) |
| **Streamable HTTP / stateless** | MCP transport over HTTP; any worker can answer any request |
| **Model service** | Unity AI Gateway endpoint with routing, fallbacks, limits, logging, policies |
| **Traffic split / canary / challenger** | Share of requests sent to each destination; a small share to test a new model |
| **Fallback** | Destination tried when the primary fails (errors, rate limits) |
| **Service policy** | Request/response guardrail evaluated by the gateway |
| **Request tags** | Key/values sent with each request for attribution and policies |
| **Progressive response** | Speak partial results while other work continues |
| **Consent gate** | Code that allows an action only after an explicit "yes" in a later turn |
