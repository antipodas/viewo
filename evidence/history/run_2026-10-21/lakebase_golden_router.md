# lakebase golden router · run of 2026-10-21 (deployed build, commit 724df73)

**Result: 1 rows returned by the deployed system** (full output [`raw/lakebase_golden_router.csv`](raw/lakebase_golden_router.csv))

| router_serial | customer_id | model | region | eircode | eircode_prefix | firmware_version | last_event_ts | last_event | power_led | fibre_led | wifi_led | wifi_clients | known_issue_id | known_issue_symptom | known_issue_resolution | remote_fix_success_rate | area_incident_id | area_incident_description | events_48h_excerpt |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| VSH6-004217 | CUST-004217 | Viewo Smart Hub 6 | Dublin | D08 XY12 | D08 | 3.4.2 | 2026-10-20T23:00:00.000Z | HEARTBEAT | green | green | off | 0 | KI-2026-117 | WiFi LED off and SSID not broadcast after overnight auto-update to 3.4.2; fibre/internet LED green; wired connection works. | Remote reboot from OSS (action remote_reboot, ~3 min). Patch 3.4.3 rolling out. | 0.92 |  |  | [{"ts":"2026-10-19T06:00:00.000Z","event":"HEARTBEAT","wifi_led":"green","wifi_clients":6,"firmware":"3.4.1"},{"ts":"2026-10-20T06:00:00.000Z","event":"HEARTBEAT","wifi_led":"green","wifi_clients":12,"firmware":"3.4.1"}, |

<details><summary>Query that produced this result</summary>

```sql
SELECT * EXCEPT (events_48h_json) , left(events_48h_json, 300) AS events_48h_excerpt
FROM viewo_care_lakebase.serving.router_status WHERE router_serial = 'VSH6-004217'
```
</details>
