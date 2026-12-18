> **Historical evidence — first deployment (2026-10-20 → 2026-10-21), pasted verbatim from that run.** That workspace deployment was torn down and redeployed from scratch on 2026-10-21, so ids and URLs below no longer resolve; at the time the golden customer was called Sarah and identity was PIN-only. **Current, re-collected evidence of the running build: [`evidence/run_2026-10-22/README.md`](../../run_2026-10-22/README.md).**

# Demo day · re-anchoring the data and the reset (2026-10-21)

The golden story is time-relative ("WiFi down since last night"). The data had been generated with anchor 2026-10-20, so on
2026-10-21 the agent would have said "since the 19th of October". This file shows the demo-day job fixing it, end to end, on the
deployed workspace. How it works: [`docs/OPERATIONS.md`](../../../docs/OPERATIONS.md#demo-day-start-from-a-known-state),
[`docs/FLOW_AND_DATA.md` §5](../../../docs/FLOW_AND_DATA.md#5-re-running-the-demo-another-day-a-clean-start).

## 1. Before — `GET /api/demo/status` on the deployed app (tab *Demo control*)

```json
{
  "today": "2026-10-21",
  "expected_failure_day": "2026-10-20",
  "golden_router": {"router_serial": "VSH6-004217", "wifi_led": "off", "firmware_version": "3.4.2", "known_issue_id": "KI-2026-117",
                    "last_event_ts": "2026-10-19T23:00:00+00:00", "wifi_failure_ts": "2026-10-19T21:07:00.000Z"},
  "bss_ops": {"claims": 44, "tickets": 26, "remote_actions": 26},
  "reset_enabled": true,
  "lakebase_ms": 5.9,
  "agent_state": {"sessions": 93, "conversations": 93, "agent_steps": 1664},
  "data_failure_day": "2026-10-19",
  "data_ready": false
}
```

## 2. The job — `databricks bundle run viewo_demo_prepare --params anchor=2026-10-21`

Run `80000000000003` of job `viewo-demo-prepare` (`900000000000012`): **TERMINATED SUCCESS in 4 min 13 s**.

| Task | What it did | Duration |
|---|---|---|
| `prepare_network_data` (`notebooks/03_prepare_demo_day.py`) | deleted the 7 old telemetry files, wrote 7 new ones (14 → 20 Oct) + `known_issues.json` + `incidents.csv` (`data_gen/network.py`); selective pipeline update: full refresh `bronze.network_telemetry`, `silver.router_events` · refresh `silver.known_issues`, `silver.network_incidents`, `gold.router_status`, `gold.ki117_exposure` | 152 s |
| `refresh_serving` (`notebooks/00_refresh_serving.py`) | re-synced the 4 Lakebase synced tables + AI Search index | 95 s |

The same job is started from the app (*Reset + load data for this day*, which also runs the reset first); this run was started
from the terminal **without** the reset, to keep the rehearsal history of the day.

## 3. Tables after the run (SQL)

```
bronze.network_telemetry   min 2026-10-14T06:00  max 2026-10-20T23:00  45,769 rows  7 source files   ← nothing left from the old anchor
silver.router_events       min 2026-10-14T06:00  max 2026-10-20T23:00  45,769 rows
gold.ki117_exposure        55 routers affected (×140 ≈ 7,700 company-wide — unchanged)
silver.network_incidents   INC-55120 Cork fibre cut started 2026-10-20T14:10 in_progress · INC-55077 resolved 2026-10-15
```

Same 45,769 events as the generator's summary for any anchor (7 days × 6,507 routers + 4 events × 55 affected routers).

## 4. After — `GET /api/demo/status`

```
golden_router: wifi_led off · firmware 3.4.2 · KI-2026-117 · last_event_ts 2026-10-20T23:00 · wifi_failure_ts 2026-10-20T21:07
data_failure_day 2026-10-20 · data_ready true · last run 80000000000003 SUCCESS (anchor 2026-10-21, tasks SUCCESS, SUCCESS)
```

The *Demo control* tab shows the green banner "Data ready for today's demo · the golden router's WiFi failure is on Tue 20 Oct
2026 = yesterday".

## 5. The agent on the deployed app — `tools/remote_test.py` (2026-10-21 14:26 CEST)

```
[ 12.8s] tech diagnosis: … WLAN_RADIO_INIT_FAILED logged at 21:07 after the FIRMWARE_AUTO_UPDATE 3.4.1→3.4.2 at 20:52 on 2026-10-20.
         Fibre LED green, no area incidents, 55 routers affected.
[ 14.2s] 🤖 Thanks Sarah, the WiFi issue is now clear. An overnight software update to your router stopped the WiFi part from
         starting up, which happened last night at 10:07 pm. …
```

21:07 UTC is spoken as 10:07 pm Irish time (`spell_since`, Europe/Dublin).

## 6. Gateway policies after the deploy that added the job

`scripts/attach_service_policies.py --dry-run` → `intent_llm: unchanged ['viewo_block_jailbreak']` · `orchestrator_llm: unchanged []` ·
`billing_reasoning_llm: unchanged ['viewo_require_registered_agent']` (the deploy changed no model service config, only grants).

## 7. Reset — not exercised on this data

*Reset the demo to zero* deletes every row of `bss_ops.billing_claims`, `tech_tickets`, `remote_actions` (MCP tool
`ops_reset_demo`, enabled by `VIEWO_DEMO_CONTROLS=on` on the MCP app) and of `agent_state.sessions`, `conversations`,
`agent_steps`. It was **not** pressed during this build: it would erase the rehearsal records listed in §1 (45 claims, 94
conversations at the time), which is the presenter's call. Covered by unit tests: the tool allow-list
(`tests/test_demo_controls.py::test_tool_not_assigned_to_the_agent_is_never_called`) guarantees no agent can reach it.
