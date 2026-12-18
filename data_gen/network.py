"""Time-relative network (OSS) data, anchored to the demo day: known issues, area incidents and 7 days of router telemetry.

Shared by `data_gen/generate.py` (full synthetic dataset) and `notebooks/03_prepare_demo_day.py` (re-anchors only this part in
the UC volume so that "WiFi down since yesterday 21:07" is yesterday on the day of the demo; everything else stays unchanged).
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

GOLDEN_ROUTER = "VSH6-004217"


def reference(anchor: date) -> dict[str, pd.DataFrame]:
    """Known issues and area incidents whose dates are relative to the anchor (KI-2026-117 opened 9 days before, Cork fibre cut yesterday)."""
    known_issues = pd.DataFrame([
        dict(issue_id="KI-2026-117", router_model="Viewo Smart Hub 6", firmware_version="3.4.2",
             symptom="WiFi LED off and SSID not broadcast after overnight auto-update to 3.4.2; fibre/internet LED green; wired connection works.",
             root_cause="WLAN radio fails to initialise after the 3.4.1→3.4.2 auto-update (event WLAN_RADIO_INIT_FAILED).",
             resolution="Remote reboot from OSS (action remote_reboot, ~3 min). Patch 3.4.3 rolling out.", remote_fix_success_rate=0.92,
             affected_routers_est=None, opened_on=str(anchor - timedelta(days=9)), status="open"),
        dict(issue_id="KI-2026-088", router_model="Viewo Smart Hub 5", firmware_version="2.9.7",
             symptom="Intermittent 5 GHz drop with some Android devices.", root_cause="Band steering timing.",
             resolution="Disable band steering for affected device from OSS.", remote_fix_success_rate=0.81,
             affected_routers_est=None, opened_on=str(anchor - timedelta(days=60)), status="mitigated"),
    ])
    incidents = pd.DataFrame([
        dict(incident_id="INC-55120", region="Cork", eircode_prefix="T12", type="fibre_cut", started_at=f"{anchor - timedelta(days=1)}T14:10:00",
             resolved_at=None, affected_customers_est=1320, status="in_progress", description="Fibre cut on the T12 backbone; crews on site."),
        dict(incident_id="INC-55077", region="Galway", eircode_prefix="H91", type="planned_maintenance", started_at=f"{anchor - timedelta(days=6)}T01:00:00",
             resolved_at=f"{anchor - timedelta(days=6)}T04:30:00", affected_customers_est=540, status="resolved", description="Planned OLT maintenance."),
    ])
    return {"network/known_issues/known_issues.json": known_issues, "network/incidents/incidents.csv": incidents}


def telemetry(routers: pd.DataFrame, anchor: date, rng: np.random.Generator) -> dict[str, pd.DataFrame]:
    """Daily heartbeat per router for the 7 days before the anchor + the KI-2026-117 pattern (firmware auto-update at 20:52, WiFi radio
    fails at 21:07) yesterday evening on ~1.2 % of Smart Hub 6 routers and on the golden customer's router. One file per day."""
    yday = anchor - timedelta(days=1)
    vsh6 = routers[routers.model == "Viewo Smart Hub 6"]
    hit = set(vsh6.router_serial.sample(frac=0.012, random_state=5)) | {GOLDEN_ROUTER}
    tel = []
    for d in range(7, 0, -1):
        day = anchor - timedelta(days=d)
        for r in routers.itertuples():
            tel.append(dict(router_serial=r.router_serial, event_ts=f"{day}T06:00:00", event_type="HEARTBEAT", power_led="green",
                            fibre_led="green", wifi_led="green", wifi_clients=int(rng.integers(2, 14)),
                            firmware_version="3.4.1" if r.model == "Viewo Smart Hub 6" else r.firmware_version, detail=None))
    for s in sorted(hit):  # sorted: set order depends on the hash seed, the draws below must not
        for t, et, fw, wifi, clients, detail in [
            ("19:00:00", "HEARTBEAT", "3.4.1", "green", 9, None),
            ("20:52:00", "FIRMWARE_AUTO_UPDATE", "3.4.2", "green", 9, "auto-update 3.4.1 → 3.4.2 completed"),
            ("21:07:00", "WLAN_RADIO_INIT_FAILED", "3.4.2", "off", 0, "WLAN radio failed to initialise after reboot"),
            ("23:00:00", "HEARTBEAT", "3.4.2", "off", 0, None)]:
            tel.append(dict(router_serial=s, event_ts=f"{yday}T{t}", event_type=et, power_led="green", fibre_led="green", wifi_led=wifi,
                            wifi_clients=clients if s == GOLDEN_ROUTER else (clients and int(rng.integers(3, 12))), firmware_version=fw, detail=detail))
    df = pd.DataFrame(tel)
    day = df.event_ts.str[:10]
    return {f"network/telemetry/telemetry_{d.replace('-', '')}.json": part.reset_index(drop=True) for d, part in df.groupby(day)}
