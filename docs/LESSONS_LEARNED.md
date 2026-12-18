# Lessons learned (Azure Databricks, West Europe · CLI 1.20 · SDK 0.154 · MLflow 3.17 · October 2026)

> Actionable summary for whoever continues this build. Ordered by how much time each lesson would save the next person. The deploy and
> demo-day runbook is in [OPERATIONS.md](OPERATIONS.md); what to tell the customer is in [WALKTHROUGH.md](WALKTHROUGH.md).

_Last updated: 2026-11-04 (second from-scratch deployment on a new workspace: lessons 56-66)._

## 0. How to work in this repo

- **Validate locally before deploying**: `pytest -q tests` (no network) for routing and guardrails; `tools/remote_test.py` for
  the deployed app. App redeploys take minutes · don't iterate on prompts by redeploying; iterate with the benchmark notebook
  locally (it uses the same prompts and gateway).
- **One routing table**: change models only in `gateway/render_model_services.py`, render, deploy. Never hand-edit
  `resources/04_ai_gateway.yml`.
- **Evidence or it didn't happen**: every number in the docs comes from `evidence/`; when behaviour changes, re-run the tool
  that produced the evidence (`--evidence` flags) and update the file.
- **No tricks**: never tune the system to one phrase of the golden call; if a case fails, fix a general mechanism and document
  it (WALKTHROUGH §3).

## Lakeflow
1. **Expectations pay for themselves on day one.** The first run dropped 45,758 of 45,769 telemetry rows on `valid_serial` · a format
   mismatch between generator and rule (6 vs 7 digits). Visible immediately in `event_log()`; a silent pipeline would have shipped empty
   router status to the agents.
2. `AUTO CDC` targets don't take `CONSTRAINT` clauses · put the checks on the source view or downstream (gold MV), and quarantine rows
   without a key in a separate MV (`silver.customer_rejects`).
3. `ai_parse_document` + `ai_extract` (v2.1, `enableCitations`) work inside a **streaming table**: each PDF is parsed once. Page images go to
   a volume via `imageOutputPath`; citation bounding boxes are in the rendered-image pixel space.
4. `ai_prep_search` (Beta) returned a single chunk for a short manual. Section-aware chunking with `aggregate()` over the parsed elements
   stays row-wise, so it works inside a streaming flow.
5. AI Search sources must be Delta tables or **streaming tables** (not materialized views) with CDF.

## Lakebase
6. **Deploy the app before running anything locally.** If you create the schema with your own identity first, the app's service principal
   cannot use it (`permission denied for schema`). Each app should create and own its schema at startup.
7. Synced tables from a **materialized view** in TRIGGERED/CONTINUOUS mode need MV change data feed (Beta, PREVIEW channel). SNAPSHOT +
   re-sync from the job is the robust choice today.
8. In-region lookups through a pooled psycopg connection are **4-7 ms**; the first query of a worker pays token minting + TLS (~0.6-0.9 s) →
   warm the pool at startup.
9. Lakehouse Sync (`create-cdf-config`) ids must match `[a-z][a-z0-9_]{0,62}`; tables need `REPLICA IDENTITY FULL`; history lands as
   `lb_<table>_history` with `_pg_change_type` · build "latest image" views on top.

## Declarative Automation Bundles (direct engine)
10. `databricks bundle schema` is the fastest way to learn new resource types (model services, Postgres projects/synced tables, Genie
    spaces, AI Search, alerts v2) · the docs lag behind.
11. AI Search index: CLI 1.20 doesn't read back `columns_to_sync` → perpetual "recreate". Omit the field.
12. Grants whose principal is `${resources.apps.<app>.service_principal_client_id}` show as "update" on every deploy (harmless drift).
13. Two apps referencing each other (resource + env var) create a **cycle**; break it by design (here: a read-only MCP tool instead of a
    cross-app grant).
14. Alert names cannot contain `/`; empty env values are rejected in app config.

## Agents, gateway and MLflow
15. **An app that writes MLflow traces to UC tables needs `MODIFY` on them** · without it the export fails silently in the app logs while
    the conversation works. Check the logs for `Failed to send trace`.
16. Tag filters in `mlflow.search_traces` don't apply to UC-stored traces yet; filter the `trace` JSON in pandas.
17. **Never trace the whole session object** with `@mlflow.trace` on a function that receives it: inputs are serialized into every trace.
    Use an explicit root span with minimal inputs.
18. **Evaluate the evaluator**: read judge rationales before acting; v1 penalised asking for a PIN; the default judge produced verdicts that
    contradicted its own rationale; a stronger judge needs a calibration set of known-bad answers.
19. Benchmarks change decisions: on the golden case every model was correct and Opus was the slowest and most expensive → routing v2
    cut turn-2 latency from 29.6 s to 23.4 s with one config change.
20. Gateway service policies still have no API · attaching them is a UI step; agent guardrails in code must hold on their own.

## Process
21. Network drops happen: write long-running results incrementally (the benchmark lost one run before inserting per row).
22. An automated safety classifier blocked a `DROP SCHEMA` during development · the right reflex was a non-destructive workaround first.

## More agent and model gotchas
23. **A classifier given chat history answers the customer.** Pass the transcript as data inside one user message and ask for JSON only.
24. **Parse JSON defensively**: models wrap JSON in prose or fences; extract the first balanced object, retry once with a stricter
    instruction, then degrade to a neutral result · never crash the turn.
25. **Frontier models differ in parameter contracts**: some reject `temperature`; thinking on/off has model-specific values
    (`between_tools`). Handle it once in the LLM client, not per agent.
26. **Read the served model from the gateway response** (`model` field) · with traffic splits you otherwise don't know which model
    produced an answer, and cost attribution is wrong.
27. **Planner + completeness check beats a single tool-using expert**: cheaper, and the expensive model never reasons over gaps.
28. **Progressive response is the biggest perceived-latency win in voice**: an interim sentence at ~2 s and the first agent's result
    as soon as it is ready matter more than shaving seconds off the reasoning model.
29. **`DatabricksMCPClient` drives its own event loop** · call it from a worker thread inside FastAPI/asyncio.
30. **Conversation-scoped side effects** (reboot overlay keyed by `conversation_id`) make demos and tests repeatable without resets.
31. **Speech keys never go to the browser**: issue short-lived tokens from the app (`/api/speech/token`) and cache them a little less
    than their lifetime.

## Data generation
32. **Plant the story and the dirt deliberately**: a golden customer with exact ground truth (+€2.53 = €1.98 + €0.55), a population
    pattern (177 mis-rated customers, 55 routers) for the business case, and dirty rows (no key, negative duration) so the quality
    checks have something real to catch.
33. **Anchor time-relative data to a parameter** (`--anchor`): "yesterday 21:07" must be yesterday on demo day.

## Evaluation
34. **Business rules are code scorers, style is judges.** The code scorers (evidence for refunds, consent before action, no PII) were
    1.00 in every run while the judges moved from 0.36 to 1.00 · the hard guarantees never depended on a judge.
35. **Split mixed criteria** ("empathetic and same language") so a failure tells you what to fix.

## Gateway service policies (validated on 2026-10-20 · `evidence/history/first_deployment_2026-10-20/gateway_policies.md`)
36. **Attaching a guardrail is a change you must regression-test.** The first traffic run with the Jailbreak policy blocked 2 of 7
    legitimate scenarios (a Spanish-speaking customer, an out-of-scope request) · at the *reply composition* step, not at the
    customer's message.
37. **Never put instructions in a `user` turn.** "CONTEXT FOR YOUR REPLY (do not read it out) … ask for their PIN" is what a prompt
    injection looks like. Instructions go in the system message; the last message carries data only. Moving *everything* to the
    system message broke the reply (the model repeated the interim message): the data message has to stay last.
38. **A blocked call is HTTP 200 with a placeholder text.** Read `databricks_service_policy` in the response and substitute a safe
    reply at every step that can be spoken. Custom function policies are fail-closed: a request without the expected tag is denied.
39. **Validating one change surfaces older defects.** The traces showed 5 of 28 billing calls failing *before* the policies: with A/B
    routing, Sonnet 5.5 wants `thinking: between_tools`, gpt-oss rejects any `thinking` field, and a single retry can land on the other
    destination. Request parameters must be valid for every destination in a routing split (or adapted per retry).
40. **Guardrails cost latency**: the Jailbreak judge adds ≈1.2 s per call (p50 1,377 → 2,555 ms). Put it where raw customer input
    enters (perception), not on internal steps · backlog B12.

## Voice output (found in the visual check of the UI, 2026-10-20)
41. **Anything the customer must be able to rely on is computed, not generated.** The claim reference was copied from the prompt's
    example ("ending one-F-one-E" for `CLM-ADD27741`; once the model even "corrected itself" aloud) and an amount was misread
    ("one euro ninety-nine each" for two +€0.99 changes). The agent briefs now carry `reference_last4_spoken` and `*_spoken`
    amounts built in code (`spell_reference`, `spell_eur`, unit-tested) and the prompt says to use them verbatim.
42. **Hide what the model must not act on yet.** "Do not ask for consent in the partial reply" was ignored once the instruction moved
    to the system message; removing `action_awaiting_consent` from the partial reply's data fixed it deterministically.
43. **Look at the product, not only at the logs.** The text-based golden test passed while the UI showed a truncated wordmark
    ("TELECC") and the issues above · a 5-minute run in the browser before every demo.

## Guardrail latency and judges (2026-10-21)
44. **A smaller evaluator is not automatically faster.** For the Jailbreak judge, Haiku 5.5 was slower than Sonnet 5 (p50 4.1 vs
    3.5 s) and gpt-oss-120b blocked 6 of 16 genuine customers. Measure with a labelled probe (`tools/policy_probe.py`) before choosing.
45. **Put the guardrail where untrusted input enters.** One `intent_llm` service with the policy, composition without it: same
    protection, ≈ 1 s less per composition call.
46. **A bundle deploy that updates a model service resets its service policies.** The bundle owns the whole `config`; policies are
    not in the schema yet. Re-attach with `scripts/attach_service_policies.py` (idempotent; `--dry-run` to check) after such a deploy.
47. **Read the judge's rationale before deciding which side to fix.** In v1 the judge was wrong; in v4 it was right (Spanish reply
    with Russian digits, PIN asked from an off-topic caller) · opposite fixes, same discipline.
48. **Judge instructions are prompts: "X is expected" became "X is required".** Calibrate each judge in both directions · it must fail
    known-bad answers *and* pass known-good ones (5/5 + 6/6 in v5).

## Demo operations (2026-10-21)
49. **Selective pipeline updates don't cascade.** `refresh_selection` / `full_refresh_selection` update only the tables listed  · 
    list the dependants (`gold.router_status`, `gold.ki117_exposure`) explicitly, with fully qualified names.
50. **To replace files under Auto Loader, delete + full-refresh the streaming tables.** A rewritten file with the same name is
    ignored by Auto Loader; a normal update would keep the old days next to the new ones.
51. **A tool the model names is not a tool the agent may call.** Enforce the Agent Registry in the tool loop (`_not_assigned`),
    not only by which specs you send · especially once the same MCP server exposes supervisor tools such as a reset.

## Audit (2026-10-21)
52. **Writes with money attached must be idempotent on the business key**, not on the request: the claim tool keyed on a fresh
    uuid let one wrong call be credited 45 times across rehearsals. Key on (customer, CDR) and return the existing claim.
53. **Facts the system already has should not round-trip through the model.** The incident time came back from the model sometimes
    in UTC, sometimes already local → "11:07 pm". Take it from the telemetry event.
54. **`${resources.apps.<name>.url}` resolved without a scheme** in this CLI version · use a bundle variable for the MCP URL.
55. **The Apps proxy overwrites `X-Forwarded-Email`.** A forged header cannot impersonate someone (good), but it also means a
    "negative" test from your own identity runs as *you*: test the 403 path with unit tests or a second identity, never with a
    destructive endpoint.

## Second deployment from scratch (2026-11-04)
Deploying the same repo on an empty workspace (its own bundle target and CLI profile) with the runbook in
[OPERATIONS.md](OPERATIONS.md#deploy-from-scratch). Everything below is now handled by the code or the runbook.

56. **One bundle target per workspace, never re-point `dev`.** Per-workspace values (host, `warehouse_id`, `workspace_url`,
    `mcp_app_url`, `experiment_id`) live in the target's `variables`; local deployment state is kept per target in
    `.databricks/bundle/<target>/`, so a new target is a clean first deploy and the old workspace stays deployable.
57. **Notebook tasks don't see environment variables.** `os.getenv("X", "<id>")` silently ran the first workspace's warehouse and
    experiment from a job. Pass per-workspace ids as **job-level parameters** from bundle variables (they reach every notebook
    task as widgets) and map widgets → env at the top of the notebook, so the same file runs as a job and locally.
58. **A create that times out may have succeeded.** A model service create returned `499 CANCELLED`, the next deploy said
    `409 ALREADY_EXISTS`: the object existed but not in the bundle state. `databricks bundle deployment bind <key> <id>` adopts it;
    deleting it would have been the destructive reflex.
59. **Judges can return unparseable output.** Inside `mlflow.genai.evaluate` a bad judge reply is one row's error; a *direct*
    scorer call (our calibration set) raises and fails the whole job task. Wrap direct judge calls: retry, then record `error`.
60. **Enabling Lakehouse Sync restarts the Lakebase compute · always restart both apps after `lakebase_setup.py`.** Every MCP
    tool returned `terminating connection due to administrator command` until the apps were restarted. Treat it as a fixed step.
61. **A fresh workspace is slow the first time.** The first serverless job runs sat `QUEUED` ~8 min; the AI Search endpoint took
    ~15 min; the first request after an app restart can get a 502 for ~10 s (the app is still starting · read the logs before
    debugging). Run the jobs in the background and keep going.
62. **Time-relative stories meet daylight saving time.** The golden failure is at 21:07 UTC: "10:07 pm" in Irish summer time,
    **"9:07 pm" after the last Sunday of October** (GMT). The agent converts correctly; scripts that quote the time must follow.
63. **Re-running a generator can regress a committed artefact.** `dashboards/build_dashboard.py` is older than the committed
    dashboard JSON (it drops the drift and churn datasets). After any generator, read `git diff` before deploying.
64. **Secrets: pipe, never paste.** A free F0 Azure AI Speech resource is enough for demos (the HD voice works on F0), and
    `az cognitiveservices account keys list … -o tsv | databricks secrets put-secret <scope> <key>` moves the key from Azure to the
    secret over stdin · it never appears on screen, in shell history or in an assistant's context.
65. **Tools should look resources up, not default to ids.** The test tools defaulted to the first workspace's app URL, Genie id and
    warehouse; now they resolve them by name in whatever workspace the profile points at (`apps.get("viewo-care-agent").url`, the
    Genie space by title, the app's SQL-warehouse resource).
66. **Don't trust the gateway response to name the served model.** On the second workspace the unified API returned the *model
    service* name in `model` (no destination in the body or headers), so the UI chips overflowed with
    `viewo_care.ai.billing_reasoning_llm` and every call was priced at the default rate. The app now reads each service's
    destinations from the deployed gateway at startup (`registry.load_routes`): one destination → that model and its price; an
    A/B split → `model_a|model_b` with a traffic-weighted cost (which side served is not visible; neither is a fallback).
    Lesson #26 still holds where the field is populated · check it on every new workspace.
