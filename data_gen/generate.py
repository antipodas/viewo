"""Synthetic raw data for Viewo Telecom (a FICTIONAL Irish quad-play operator).

Writes the *raw landing zone* exactly as source systems would drop it — mixed formats, many files,
some dirty rows on purpose so the Lakeflow pipeline's expectations have something to catch:

    out/landing/crm/customers/        CSV change extracts (op = UPSERT/DELETE, updated_at)  → AUTO CDC (SCD1)
    out/landing/crm/lines/            JSON lines
    out/landing/crm/products/         CSV
    out/landing/crm/switching/        CSV — requests to switch operator in the last 60 days (churn label for the propensity model)
    out/landing/billing/tariff_plans/ JSON
    out/landing/billing/price_changes/ CSV
    out/landing/billing/rating_codes/ CSV
    out/landing/billing/cdrs/         JSON lines, one file per day (Auto Loader, incremental)
    out/landing/billing/invoices/     Parquet headers + lines, one file per month
    out/landing/billing/invoice_pdfs/ PDF bills (ai_parse_document + ai_extract)
    out/landing/network/routers/      CSV
    out/landing/network/telemetry/    JSON lines router events, one file per day
    out/landing/network/known_issues/ JSON
    out/landing/network/incidents/    CSV
    out/landing/care/contacts/        Parquet — 12 months of human-handled care contacts (business baseline)
    out/landing/ai_ops/               Parquet — 45-day AI pilot telemetry (observability history)
    out/landing/knowledge/            Router manual PDF + internal KB articles (JSON)

Everything is deterministic (seed 42). One "golden" customer drives the live demo story:
Alex Byrne (CUST-004217, DNI 71234217C) — bill went up €2.53 (= €1.98 CPI price rise, legitimate + €0.55 call wrongly rated with the
legacy code NFX_LEGACY_OOB on an unlimited-calls plan) and WiFi down since yesterday 21:07 after a firmware auto-update.

Usage: python data_gen/generate.py [--customers 10000] [--anchor 2026-10-20]
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

import network
import pdfs

SEED = 42
VAT = 0.23
ROOT = Path(__file__).resolve().parent.parent / "out" / "landing"
GOLDEN = dict(customer_id="CUST-004217", first_name="Alex", last_name="Byrne", email="alex.byrne@example.com",
              national_id="71234217C", phone_main="0871234217", date_of_birth="1986-04-12", security_pin="4817", segment="Premium",
              plan_id="VX-UNL-4", city="Dublin", region="Dublin", eircode="D08 XY12", tenure_months=97,
              value_tier="Gold", preferred_channel="voice", nps_last=7, churn_risk_score=0.31,
              iban="IE29VWBK93115212344217", bank_name="Liffey Bank")
GOLDEN_ROUTER = network.GOLDEN_ROUTER
DNI_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
SWITCH_WINDOW_DAYS = 60

def national_ids(n: int) -> list[str]:
    """Unique, checksum-valid Spanish DNIs (8 digits + control letter). Own RNG so the rest of the dataset is unchanged."""
    r, seen, out = np.random.default_rng(SEED + 7), set(), []
    while len(out) < n:
        d = int(r.integers(10_000_000, 99_999_999))
        if d not in seen:
            seen.add(d)
            out.append(f"{d}{DNI_LETTERS[d % 23]}")
    return out

REGIONS = {  # region: (cities, eircode prefixes, weight)
    "Dublin": (["Dublin"], ["D01", "D02", "D04", "D06", "D08", "D12", "D15", "D24"], 0.32),
    "Cork": (["Cork", "Cobh", "Midleton"], ["T12", "T23", "P25"], 0.14),
    "Galway": (["Galway", "Oranmore"], ["H91", "H65"], 0.09),
    "Limerick": (["Limerick", "Ennis"], ["V94", "V95"], 0.08),
    "Leinster": (["Kildare", "Naas", "Navan", "Wicklow", "Drogheda"], ["W91", "W23", "C15", "A67", "A92"], 0.22),
    "Munster/Connacht": (["Waterford", "Sligo", "Tralee", "Kilkenny"], ["X91", "F91", "V92", "R95"], 0.15),
}
PLANS = [
    # plan_id, name, monthly fee (incl VAT), unlimited national calls, fibre speed, tv, mobile lines
    ("VX-UNL-4", "Viewo Unlimited x4", 109.99, True, "1 Gb", True, 4),
    ("VX-UNL-2", "Viewo Unlimited x2", 84.99, True, "1 Gb", True, 2),
    ("VX-FIB-TV", "Fibre 500 + TV", 64.99, False, "500 Mb", True, 0),
    ("VX-FIB-500", "Fibre 500", 44.99, False, "500 Mb", False, 0),
    ("VX-MOB-UNL", "Mobile Unlimited", 29.99, True, None, False, 1),
    ("VX-MOB-20", "Mobile 20 GB", 17.99, False, None, False, 1),
]
PLAN_WEIGHTS = [0.14, 0.18, 0.17, 0.16, 0.20, 0.15]
REASONS = [  # care contact reason, share, human AHT seconds (mean), FCR, truck-roll prob
    ("billing_query", 0.17, 540, 0.74, 0.0), ("billing_dispute", 0.07, 780, 0.52, 0.0),
    ("wifi_issue", 0.13, 720, 0.58, 0.16), ("fibre_outage", 0.06, 480, 0.66, 0.22),
    ("tv_issue", 0.05, 600, 0.63, 0.08), ("plan_change", 0.12, 420, 0.86, 0.0),
    ("move_home", 0.04, 900, 0.71, 0.35), ("device_support", 0.09, 510, 0.69, 0.0),
    ("roaming", 0.04, 360, 0.82, 0.0), ("cancellation", 0.05, 660, 0.48, 0.0),
    ("payment_arrangement", 0.06, 450, 0.80, 0.0), ("other", 0.12, 400, 0.77, 0.0),
]
CHANNEL_COST = {"voice": 4.80, "webchat": 1.90, "whatsapp": 2.10, "app": 1.60}  # fully loaded human cost per contact (EUR)


def switch_requests(cust: pd.DataFrame, contacts: pd.DataFrame, anchor: date) -> pd.DataFrame:
    """Requests to switch operator (port-out / cancellation) received in the last 60 days: the churn event the propensity model
    learns. Drawn from a logistic function of what each customer experienced in the 90 days BEFORE that window (unresolved and
    repeated contacts, cancellation calls, billing disputes, WiFi faults, low CSAT) plus NPS, tenure and value tier, so the signal
    is real and point-in-time. Own RNG, so the rest of the dataset is unchanged."""
    r = np.random.default_rng(SEED + 11)
    t0 = pd.Timestamp(anchor - timedelta(days=SWITCH_WINDOW_DAYS))
    c = contacts.assign(ts=pd.to_datetime(contacts.contact_ts))
    c = c[(c.ts < t0) & (c.ts >= t0 - pd.Timedelta(days=90))]
    f = pd.DataFrame({"unresolved": (~c.resolved_first_contact), "cancel": c.reason == "cancellation", "disputes": c.reason == "billing_dispute",
                      "faults": c.reason.isin(["wifi_issue", "fibre_outage"]), "low_csat": c.csat <= 2, "customer_id": c.customer_id})
    f = f.groupby("customer_id").sum()
    d = cust.set_index("customer_id")[["tenure_months", "nps_last", "value_tier"]].join(f).fillna(0)
    logit = (-2.1 + 1.7 * d.cancel + 0.55 * d.unresolved + 0.45 * d.disputes + 0.35 * d.faults + 0.35 * d.low_csat
             - 0.24 * (d.nps_last - 5) - 0.011 * np.minimum(d.tenure_months, 120) + np.where(d.tenure_months < 12, 0.6, 0.0)
             + d.value_tier.map({"Bronze": 0.25, "Silver": 0.0, "Gold": -0.35}))
    hit = d.index[(r.random(len(d)) < 1 / (1 + np.exp(-logit))) & (d.index != GOLDEN["customer_id"])]
    return pd.DataFrame(dict(
        request_id=[f"SW-{k + 1:06d}" for k in range(len(hit))], customer_id=hit,
        requested_at=[(t0 + pd.Timedelta(minutes=int(m))).isoformat() for m in r.integers(0, SWITCH_WINDOW_DAYS * 1440, len(hit))],
        requested_via=r.choice(["gaining_operator", "voice", "web", "retail"], len(hit), p=[0.55, 0.25, 0.15, 0.05]),
        gaining_operator=r.choice(["Nordfibre", "Tricom", "Vantel", "CableLink", "PureLine"], len(hit), p=[0.3, 0.22, 0.25, 0.15, 0.08]),
        status=r.choice(["retention_offer_accepted", "switch_pending", "switch_scheduled"], len(hit), p=[0.35, 0.4, 0.25])))


def write(df: pd.DataFrame, rel: str, fmt: str):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "csv":
        df.to_csv(p, index=False)
    elif fmt == "json":
        df.to_json(p, orient="records", lines=True, date_format="iso", force_ascii=False)
    else:
        df.to_parquet(p, index=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--customers", type=int, default=10_000)
    ap.add_argument("--anchor", default=date.today().isoformat(), help="demo day; 'yesterday' is relative to this")
    args = ap.parse_args()
    rng = np.random.default_rng(SEED)
    random.seed(SEED)
    fake = Faker("en_IE")
    Faker.seed(SEED)
    anchor = date.fromisoformat(args.anchor)
    if ROOT.exists():
        shutil.rmtree(ROOT)

    # ----------------------------------------------------------------------------- CRM
    n = args.customers
    region_names = list(REGIONS)
    region_w = np.array([REGIONS[r][2] for r in region_names]); region_w /= region_w.sum()
    rows = []
    for i in range(1, n + 1):
        cid = f"CUST-{i:06d}"
        reg = region_names[rng.choice(len(region_names), p=region_w)]
        cities, prefixes, _ = REGIONS[reg]
        plan = PLANS[rng.choice(len(PLANS), p=PLAN_WEIGHTS)]
        first, last = fake.first_name(), fake.last_name()
        rows.append(dict(
            customer_id=cid, first_name=first, last_name=last,
            email=f"{first.lower()}.{last.lower().replace(' ', '').replace(chr(39), '')}{i % 97}@example.com",
            phone_main=f"08{rng.integers(3, 10)}{rng.integers(1_000_000, 9_999_999)}",
            date_of_birth=str(fake.date_of_birth(minimum_age=19, maximum_age=88)),
            security_pin=f"{rng.integers(0, 10_000):04d}", segment=rng.choice(["Consumer", "Premium", "SOHO"], p=[0.71, 0.21, 0.08]),
            plan_id=plan[0], city=random.choice(cities), region=reg,
            eircode=f"{random.choice(prefixes)} {fake.bothify('??##').upper()}",
            tenure_months=int(rng.integers(1, 180)), value_tier=rng.choice(["Bronze", "Silver", "Gold"], p=[0.45, 0.38, 0.17]),
            preferred_channel=rng.choice(list(CHANNEL_COST), p=[0.52, 0.2, 0.16, 0.12]),
            nps_last=int(rng.integers(0, 11)), churn_risk_score=round(float(rng.beta(2, 6)), 3),
            iban=f"IE{rng.integers(10, 99)}{random.choice(['VWBK', 'NRDB', 'PRLB', 'TRKB'])}{rng.integers(10**13, 10**14 - 1)}",
            bank_name=random.choice(["Liffey Bank", "Shannon Credit Union", "Dublin Coastal Bank", "Boyne Savings"]),
        ))
    cust = pd.DataFrame(rows)
    ids = [x for x in national_ids(n + 1) if x != GOLDEN["national_id"]][:n]
    cust.insert(cust.columns.get_loc("phone_main"), "national_id", ids)
    gi = int(GOLDEN["customer_id"].split("-")[1]) - 1
    for k, v in GOLDEN.items():
        cust.at[gi, k] = v
    cust["op"] = "UPSERT"
    cust["updated_at"] = pd.Timestamp(anchor - timedelta(days=30)).isoformat()
    # Initial full extract + a later change extract (plan changes, a deletion, a dirty row) → exercises AUTO CDC + expectations
    write(cust, "crm/customers/customers_full_" + (anchor - timedelta(days=30)).strftime("%Y%m%d") + ".csv", "csv")
    changes = cust.sample(120, random_state=SEED).copy()
    changes = changes[changes.customer_id != GOLDEN["customer_id"]]
    changes["plan_id"] = [PLANS[rng.choice(len(PLANS), p=PLAN_WEIGHTS)][0] for _ in range(len(changes))]
    changes["updated_at"] = pd.Timestamp(anchor - timedelta(days=3)).isoformat()
    deleted = changes.head(5).copy(); deleted["op"] = "DELETE"
    dirty = changes.head(3).copy(); dirty["customer_id"] = None  # no key → dropped by expectation
    write(pd.concat([changes.iloc[5:], deleted, dirty]), "crm/customers/customers_delta_" + (anchor - timedelta(days=3)).strftime("%Y%m%d") + ".csv", "csv")
    cust = cust[~cust.customer_id.isin(deleted.customer_id)]

    plans = {p[0]: p for p in PLANS}
    lines, products = [], []
    for c in cust.itertuples():
        p = plans[c.plan_id]
        if p[4]:
            products.append(dict(customer_id=c.customer_id, product_code="FIBRE", product_name=f"Fibre {p[4]}", monthly_fee_eur=round(p[2] * 0.55, 2)))
            lines.append(dict(line_id=f"LN-{c.customer_id[5:]}-F", customer_id=c.customer_id, msisdn=f"01{random.randint(2000000, 9999999)}",
                              line_type="fixed", plan_id=c.plan_id, status="active"))
        if p[5]:
            products.append(dict(customer_id=c.customer_id, product_code="TV", product_name="Viewo TV Plus", monthly_fee_eur=round(p[2] * 0.25, 2)))
        for m in range(p[6]):
            lines.append(dict(line_id=f"LN-{c.customer_id[5:]}-M{m + 1}", customer_id=c.customer_id,
                              msisdn=GOLDEN["phone_main"] if (c.customer_id == GOLDEN["customer_id"] and m == 0) else f"08{random.randint(3, 9)}{random.randint(1000000, 9999999)}",
                              line_type="mobile", plan_id=c.plan_id, status="active"))
    lines_df, products_df = pd.DataFrame(lines), pd.DataFrame(products)
    write(lines_df, "crm/lines/lines.json", "json")
    write(products_df, "crm/products/products.csv", "csv")

    # ----------------------------------------------------------------------------- Billing reference data
    tariffs = pd.DataFrame([dict(plan_id=p[0], plan_name=p[1], monthly_fee_eur=p[2], unlimited_national_calls=p[3],
                                 fibre_speed=p[4], includes_tv=p[5], mobile_lines=p[6]) for p in PLANS])
    write(tariffs, "billing/tariff_plans/tariff_plans.json", "json")
    write(pd.DataFrame([
        dict(code="NAT_FIX_INC", description="National fixed call, included in plan", billable_on_unlimited=False, status="active"),
        dict(code="NAT_MOB_INC", description="National mobile call, included in plan", billable_on_unlimited=False, status="active"),
        dict(code="NAT_FIX_PPM", description="National fixed call, pay per minute", billable_on_unlimited=False, status="active"),
        dict(code="NAT_MOB_PPM", description="National mobile call, pay per minute", billable_on_unlimited=False, status="active"),
        dict(code="INTL_EU", description="International call, EU zone", billable_on_unlimited=True, status="active"),
        dict(code="PREMIUM_15XX", description="Premium-rate number", billable_on_unlimited=True, status="active"),
        dict(code="NFX_LEGACY_OOB", description="LEGACY national fixed out-of-bundle code (pre-2025 rating engine). Must not be billed on unlimited plans.",
             billable_on_unlimited=False, status="legacy"),
    ]), "billing/rating_codes/rating_codes.csv", "csv")
    latest_start = date(anchor.year, anchor.month, 1) - timedelta(days=1)
    latest_start = date(latest_start.year, latest_start.month, 1)  # previous calendar month = latest billed period
    months = [(latest_start - pd.DateOffset(months=k)).date() for k in range(5, -1, -1)]  # 6 billed months, oldest first
    rise_eff = latest_start
    write(pd.DataFrame([
        dict(change_id="PC-2026-CPI-FIB", product_code="FIBRE", plan_ids="VX-UNL-4,VX-UNL-2,VX-FIB-TV,VX-FIB-500", old_fee_eur=None, delta_eur=0.99,
             effective_date=str(rise_eff), notified_on=str(rise_eff - timedelta(days=45)), reason="Annual CPI-linked price adjustment (contract clause 8.2), notified 45 days in advance"),
        dict(change_id="PC-2026-CPI-TV", product_code="TV", plan_ids="VX-UNL-4,VX-UNL-2,VX-FIB-TV", old_fee_eur=None, delta_eur=0.99,
             effective_date=str(rise_eff), notified_on=str(rise_eff - timedelta(days=45)), reason="Annual CPI-linked price adjustment (contract clause 8.2), notified 45 days in advance"),
    ]), "billing/price_changes/price_changes.csv", "csv")

    # ----------------------------------------------------------------------------- CDRs (last 2 billed months)
    mobile = lines_df[lines_df.line_type == "mobile"].merge(cust[["customer_id", "plan_id"]], on="customer_id", suffixes=("", "_c"))
    unl = {p[0] for p in PLANS if p[3]}
    leak_customers = set(mobile[mobile.plan_id.isin(unl)].customer_id.drop_duplicates().sample(frac=0.034, random_state=7))
    leak_customers.discard(GOLDEN["customer_id"])
    cdr_rows = []
    cid_counter = 0
    for m0 in months[-2:]:
        m1 = (pd.Timestamp(m0) + pd.DateOffset(months=1)).date()
        days = (m1 - m0).days
        for ln in mobile.itertuples():
            k = int(rng.poisson(5))
            for _ in range(k):
                cid_counter += 1
                ts = datetime.combine(m0 + timedelta(days=int(rng.integers(0, days))), datetime.min.time()) + timedelta(seconds=int(rng.integers(7 * 3600, 23 * 3600)))
                dest = rng.choice(["national_fixed", "national_mobile", "international", "premium"], p=[0.38, 0.55, 0.05, 0.02])
                dur = int(rng.gamma(2.0, 110)) + 5
                if dest == "national_fixed":
                    code = "NAT_FIX_INC" if ln.plan_id in unl else "NAT_FIX_PPM"
                elif dest == "national_mobile":
                    code = "NAT_MOB_INC" if ln.plan_id in unl else "NAT_MOB_PPM"
                elif dest == "international":
                    code = "INTL_EU"
                else:
                    code = "PREMIUM_15XX"
                charge = 0.0 if code.endswith("_INC") else round(dur / 60 * {"NAT_FIX_PPM": 0.09, "NAT_MOB_PPM": 0.12, "INTL_EU": 0.29, "PREMIUM_15XX": 1.10}[code], 4)
                cdr_rows.append(dict(cdr_id=f"CDR-{cid_counter:09d}", line_id=ln.line_id, customer_id=ln.customer_id, msisdn=ln.msisdn,
                                     call_start=ts.isoformat(), duration_s=dur, destination_type=dest, called_number=f"0{random.randint(1, 9)}{random.randint(1000000, 9999999)}",
                                     rating_code=code, charge_eur_ex_vat=charge))
            # Revenue-leakage pattern: legacy code applied to included national fixed calls on unlimited plans
            if ln.customer_id in leak_customers and m0 == months[-1]:
                for _ in range(int(rng.integers(1, 4))):
                    cid_counter += 1
                    dur = int(rng.gamma(2.0, 120)) + 30
                    ts = datetime.combine(m0 + timedelta(days=int(rng.integers(0, days))), datetime.min.time()) + timedelta(seconds=int(rng.integers(9 * 3600, 21 * 3600)))
                    cdr_rows.append(dict(cdr_id=f"CDR-{cid_counter:09d}", line_id=ln.line_id, customer_id=ln.customer_id, msisdn=ln.msisdn,
                                         call_start=ts.isoformat(), duration_s=dur, destination_type="national_fixed", called_number=f"01{random.randint(2000000, 9999999)}",
                                         rating_code="NFX_LEGACY_OOB", charge_eur_ex_vat=round(max(0.25, dur / 60 * 0.09), 4)))
    # Golden customer: exactly one wrongly-rated call (€0.45 ex VAT → €0.55 incl. VAT) in the latest month
    cid_counter += 1
    golden_cdr = dict(cdr_id="CDR-GOLD-000001", line_id=f"LN-{GOLDEN['customer_id'][5:]}-M1", customer_id=GOLDEN["customer_id"], msisdn=GOLDEN["phone_main"],
                      call_start=datetime.combine(latest_start + timedelta(days=13), datetime.min.time()).replace(hour=18, minute=42).isoformat(),
                      duration_s=300, destination_type="national_fixed", called_number="014785523", rating_code="NFX_LEGACY_OOB", charge_eur_ex_vat=0.45)
    cdr = pd.DataFrame([r for r in cdr_rows if r["customer_id"] != GOLDEN["customer_id"] or r["rating_code"].endswith("_INC")] + [golden_cdr])
    cdr.loc[cdr.sample(25, random_state=3).index, "duration_s"] = -1  # dirty rows → expectation drop
    cdr["call_day"] = cdr.call_start.str[:10]
    for d, part in cdr.groupby("call_day"):
        write(part.drop(columns="call_day"), f"billing/cdrs/cdrs_{d.replace('-', '')}.json", "json")

    # ----------------------------------------------------------------------------- Invoices (6 months, all customers)
    usage = cdr[cdr.duration_s > 0].assign(month=pd.to_datetime(cdr.call_start).dt.to_period("M").astype(str)).groupby(["customer_id", "month"]).charge_eur_ex_vat.sum()
    prod_fee = products_df.groupby(["customer_id", "product_code"]).monthly_fee_eur.sum().unstack(fill_value=0)
    inv_rows, line_rows = [], []
    for c in cust.itertuples():
        p = plans[c.plan_id]
        mob_fee = round(p[2] - (prod_fee.loc[c.customer_id].sum() if c.customer_id in prod_fee.index else 0), 2)
        for mi, m0 in enumerate(months):
            per = str(pd.Period(m0, "M"))
            rise = m0 >= rise_eff
            fib = float(prod_fee.loc[c.customer_id].get("FIBRE", 0)) if c.customer_id in prod_fee.index else 0.0
            tv = float(prod_fee.loc[c.customer_id].get("TV", 0)) if c.customer_id in prod_fee.index else 0.0
            fib += 0.99 if (rise and fib) else 0
            tv += 0.99 if (rise and tv) else 0
            use = round(float(usage.get((c.customer_id, per), 0.0)) * (1 + VAT), 2)
            other = 2.50 if c.segment == "SOHO" else 0.0
            promo = -5.00 if (c.tenure_months > 60 and c.value_tier == "Gold") else 0.0
            total = round(fib + tv + max(mob_fee, 0) + use + other + promo, 2)
            inv_id = f"INV-{per.replace('-', '')}-{c.customer_id[5:]}"
            issue = (pd.Timestamp(m0) + pd.DateOffset(months=1)).date()
            inv_rows.append(dict(invoice_id=inv_id, customer_id=c.customer_id, billing_period=per, period_start=str(m0),
                                 period_end=str((pd.Timestamp(m0) + pd.DateOffset(months=1) - pd.Timedelta(days=1)).date()),
                                 issue_date=str(issue), due_date=str(issue + timedelta(days=14)), connectivity_eur=round(fib, 2), tv_eur=round(tv, 2),
                                 mobile_eur=round(max(mob_fee, 0), 2), usage_eur=use, other_fees_eur=other, promotions_eur=promo,
                                 total_eur=total, vat_eur=round(total - total / (1 + VAT), 2), currency="EUR", status="issued" if mi == 5 else "paid"))
            for sec, amt in [("Connectivity", fib), ("TV", tv), ("Mobile", max(mob_fee, 0)), ("Usage", use), ("Other fees", other), ("Promotions", promo)]:
                if amt:
                    line_rows.append(dict(invoice_id=inv_id, customer_id=c.customer_id, section=sec, concept={
                        "Connectivity": f"Fibre {p[4]} monthly fee", "TV": "Viewo TV Plus monthly fee", "Mobile": f"{p[1]} mobile lines",
                        "Usage": "Calls outside your bundle", "Other fees": "Business support add-on", "Promotions": "Loyalty discount"}[sec],
                        amount_eur=round(amt, 2), amount_ex_vat_eur=round(amt / (1 + VAT), 2), phone_line=GOLDEN["phone_main"] if (sec == "Usage" and c.customer_id == GOLDEN["customer_id"]) else None))
    inv = pd.DataFrame(inv_rows)
    lin = pd.DataFrame(line_rows)
    for per, part in inv.groupby("billing_period"):
        write(part, f"billing/invoices/headers/invoices_{per.replace('-', '')}.parquet", "parquet")
        write(lin[lin.invoice_id.isin(part.invoice_id)], f"billing/invoices/lines/invoice_lines_{per.replace('-', '')}.parquet", "parquet")

    # PDF bills: golden customer's 3 latest + 5 other customers' latest (document-AI path)
    pdf_dir = ROOT / "billing/invoice_pdfs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    golden_inv = inv[inv.customer_id == GOLDEN["customer_id"]].tail(3)
    others = inv[(inv.billing_period == str(pd.Period(months[-1], "M"))) & (inv.customer_id != GOLDEN["customer_id"])].sample(5, random_state=11)
    golden_row = cust[cust.customer_id == GOLDEN["customer_id"]].iloc[0]
    for r in pd.concat([golden_inv, others]).itertuples():
        c = cust[cust.customer_id == r.customer_id].iloc[0]
        holder = f"{c.first_name} {c.last_name}"
        if r.customer_id == GOLDEN["customer_id"]:
            holder = "Alex Byrne-Kelly"  # data-quality hook: bill holder name differs from CRM
        calls = cdr[(cdr.customer_id == r.customer_id) & (cdr.charge_eur_ex_vat > 0) & (cdr.duration_s > 0) & (cdr.call_start.str[:7] == r.billing_period)]
        calls = [dict(date=x.call_start[:10], time=x.call_start[11:16], line=x.msisdn, number=x.called_number,
                      duration=f"{x.duration_s // 60}:{x.duration_s % 60:02d}", amount=round(x.charge_eur_ex_vat, 2)) for x in calls.itertuples()]
        pdfs.invoice_pdf(pdf_dir / f"{r.invoice_id}.pdf", r._asdict(), lin[lin.invoice_id == r.invoice_id].to_dict("records"), c.to_dict() | {"holder_name": holder, "calls": calls},
                         plans[c.plan_id][1])
    print("pdf bills:", len(list(pdf_dir.glob("*.pdf"))), "golden:", golden_row.customer_id)

    # ----------------------------------------------------------------------------- Network (OSS)
    fixed = cust[cust.plan_id.isin([p[0] for p in PLANS if p[4]])]
    routers = pd.DataFrame(dict(
        router_serial=[f"VSH6-{cid[5:]}" if rng.random() < 0.7 else f"VSH5-{cid[5:]}" for cid in fixed.customer_id],
        customer_id=fixed.customer_id.values, eircode=fixed.eircode.values, region=fixed.region.values))
    routers.loc[routers.customer_id == GOLDEN["customer_id"], "router_serial"] = GOLDEN_ROUTER
    routers["model"] = np.where(routers.router_serial.str.startswith("VSH6"), "Viewo Smart Hub 6", "Viewo Smart Hub 5")
    routers["firmware_version"] = np.where(routers.model == "Viewo Smart Hub 6", "3.4.1", "2.9.7")  # as provisioned; live version comes from telemetry
    routers["installed_on"] = [str(anchor - timedelta(days=int(d))) for d in rng.integers(30, 2500, len(routers))]
    write(routers, "network/routers/routers.csv", "csv")
    for rel, df in network.reference(anchor).items():
        write(df, rel, "json" if rel.endswith(".json") else "csv")

    # Telemetry: daily heartbeat per router for 7 days + the KI-2026-117 pattern yesterday evening (data_gen/network.py)
    tel_files = network.telemetry(routers, anchor, rng)
    for rel, part in tel_files.items():
        write(part, rel, "json")
    tel_df = pd.concat(tel_files.values())
    hit = set(tel_df[tel_df.event_type == "WLAN_RADIO_INIT_FAILED"].router_serial)

    # ----------------------------------------------------------------------------- Care contact history (human baseline, 12 months)
    rs = np.array([r[1] for r in REASONS]); rs /= rs.sum()
    ncont = int(n * 1.9)
    ci = rng.integers(0, len(cust), ncont)
    ri = rng.choice(len(REASONS), ncont, p=rs)
    start = anchor - timedelta(days=365)
    cont = []
    for k in range(ncont):
        reason, _, aht, fcr, troll = REASONS[ri[k]]
        ch = rng.choice(list(CHANNEL_COST), p=[0.58, 0.18, 0.14, 0.10])
        resolved = rng.random() < fcr
        hours = rng.gamma(4, aht / 4) / 3600
        cont.append(dict(contact_id=f"CT-{k + 1:07d}", customer_id=cust.customer_id.iloc[ci[k]], contact_ts=(datetime.combine(start, datetime.min.time()) + timedelta(minutes=int(rng.integers(0, 365 * 1440)))).isoformat(),
                         channel=ch, reason=reason, handled_by="human", handle_time_s=int(hours * 3600) + 60, transfers=int(rng.poisson(0.2 if resolved else 0.9)),
                         resolved_first_contact=bool(resolved), repeat_within_7d=bool((not resolved) and rng.random() < 0.55),
                         truck_roll=bool(rng.random() < troll), truck_roll_cost_eur=95.0 if rng.random() < troll else 0.0,
                         contact_cost_eur=CHANNEL_COST[ch] * (1.6 if reason in ("billing_dispute", "move_home") else 1.0),
                         csat=int(np.clip(rng.normal(4.0 if resolved else 2.6, 0.8), 1, 5)), nps=int(np.clip(rng.normal(7.5 if resolved else 4.0, 2), 0, 10))))
    cont_df = pd.DataFrame(cont)
    cont_df["truck_roll_cost_eur"] = np.where(cont_df.truck_roll, 95.0, 0.0)
    write(cont_df, "care/contacts/contacts_12m.parquet", "parquet")

    # ----------------------------------------------------------------------------- AI pilot observability (45 days, synthetic)
    ai_int, ai_steps = [], []
    pilot_start = anchor - timedelta(days=45)
    models = {"orchestrator": [("claude-haiku-5-5", 1.0)], "billing_agent": [("claude-opus-5-5", 0.8), ("claude-sonnet-5-5", 0.2)],
              "tech_support_agent": [("claude-haiku-5-5", 0.9), ("llama-4-maverick", 0.1)]}
    price = {"claude-haiku-5-5": (0.92, 4.60), "claude-opus-5-5": (4.60, 23.0), "claude-sonnet-5-5": (2.76, 13.8), "llama-4-maverick": (0.46, 1.38)}
    sid = 0
    for d in range(45):
        day = pilot_start + timedelta(days=d)
        vol = int(220 + d * 9 + rng.normal(0, 18))
        anomaly = d == 31  # retry storm after a fallback misconfiguration
        for _ in range(vol):
            sid += 1
            reason = rng.choice(["billing_query", "billing_dispute", "wifi_issue", "fibre_outage", "billing_query+wifi_issue"], p=[0.38, 0.12, 0.3, 0.08, 0.12])
            ch = rng.choice(list(CHANNEL_COST), p=[0.5, 0.2, 0.18, 0.12])
            contained = rng.random() < (0.58 if d < 22 else 0.69)  # prompt v2 release on day 22
            iid = f"AI-{sid:07d}"
            ts = datetime.combine(day, datetime.min.time()) + timedelta(minutes=int(rng.integers(7 * 60, 23 * 60)))
            cost = 0.0
            agents = ["orchestrator"] + (["billing_agent"] if "billing" in reason else []) + (["tech_support_agent"] if ("wifi" in reason or "fibre" in reason) else [])
            for a in agents:
                for s in range(int(rng.integers(2, 5))):
                    mdl = models[a][rng.choice(len(models[a]), p=[m[1] for m in models[a]])][0]
                    tin, tout = int(rng.integers(900, 6000)), int(rng.integers(80, 900))
                    failed = rng.random() < (0.21 if anomaly else 0.012)
                    c = tin / 1e6 * price[mdl][0] + tout / 1e6 * price[mdl][1]
                    cost += c * (2 if failed else 1)
                    ai_steps.append(dict(interaction_id=iid, step_ts=(ts + timedelta(seconds=s * 3)).isoformat(), agent=a, step_type="llm", model=mdl,
                                         input_tokens=tin, output_tokens=tout, latency_ms=int(rng.gamma(3, 600 if "opus" in mdl else 250)),
                                         status="retry" if failed else "ok", cost_eur=round(c * (2 if failed else 1), 6)))
            ai_int.append(dict(interaction_id=iid, started_at=ts.isoformat(), channel=ch, primary_intent=reason.split("+")[0], multi_intent="+" in reason,
                               resolution="contained" if contained else "escalated", handle_time_s=int(rng.gamma(4, 18)), ai_cost_eur=round(cost, 5),
                               human_cost_avoided_eur=CHANNEL_COST[ch] if contained else 0.0, refunded_eur=round(float(rng.choice([0, 0, 0, 0.55, 1.10, 2.35])), 2) if "billing" in reason else 0.0,
                               truck_roll_avoided="wifi" in reason and contained and rng.random() < 0.14, csat=int(np.clip(rng.normal(4.3 if contained else 3.1, 0.7), 1, 5)),
                               source="pilot_synthetic"))
    write(pd.DataFrame(ai_int), "ai_ops/interactions/ai_interactions_pilot.parquet", "parquet")
    write(pd.DataFrame(ai_steps), "ai_ops/steps/ai_agent_steps_pilot.parquet", "parquet")
    write(pd.DataFrame([dict(release_date=str(pilot_start + timedelta(days=22)), asset="orchestrator_compose", version="v2", note="Prompt v2 after LLM-judge evaluation (language + no-unexecuted-actions rule)"),
                        dict(release_date=str(pilot_start + timedelta(days=31)), asset="billing_reasoning_llm", version="fallback-misconfig", note="Fallback misconfiguration → retry storm (rolled back next day)"),
                        dict(release_date=str(pilot_start + timedelta(days=32)), asset="billing_reasoning_llm", version="rollback", note="Rollback + alert on retry rate")]),
          "ai_ops/releases/release_events.csv", "csv")

    # ----------------------------------------------------------------------------- Switching requests (churn label)
    switches = switch_requests(cust, cont_df, anchor)
    write(switches, "crm/switching/switch_requests.csv", "csv")

    # ----------------------------------------------------------------------------- Knowledge
    kdir = ROOT / "knowledge/manuals"
    kdir.mkdir(parents=True, exist_ok=True)
    pdfs.manual_pdf(kdir / "viewo_smart_hub_6_user_and_support_manual.pdf")
    write(pd.DataFrame([
        dict(article_id="KB-WIFI-117", title="Smart Hub 6: WiFi off after auto-update 3.4.2 (KI-2026-117)", audience="agents", updated_on=str(anchor - timedelta(days=8)),
             body="Symptom: after the overnight auto-update to firmware 3.4.2 the WiFi LED stays off and the network name is not visible, while the Fibre LED is green and wired devices work. "
                  "Cause: WLAN radio initialisation failure (event WLAN_RADIO_INIT_FAILED). Resolution: 1) Remote reboot from OSS (remote_reboot, about 3 minutes). "
                  "2) If the customer prefers, unplug the hub for 30 seconds and plug it back in; wait 2–3 minutes. 3) A factory reset is NOT needed. "
                  "4) If WiFi is still off after the reboot, open a level-2 ticket and book an engineer visit. Patch 3.4.3 is rolling out automatically. Remote reboot success rate: 92%."),
        dict(article_id="KB-WIFI-003", title="Reading the Smart Hub lights", audience="agents", updated_on=str(anchor - timedelta(days=130)),
             body="Power green + Fibre green + WiFi off: wireless-only problem, the fibre line is working; not an area outage. Fibre red or off: possible fibre cut, check area incidents before rebooting. "
                  "Power off: check the power supply. All lights off after a reboot: possible hardware fault, arrange a hub replacement."),
        dict(article_id="KB-CARE-009", title="Communicating during WiFi incidents", audience="agents", updated_on=str(anchor - timedelta(days=170)),
             body="Acknowledge the impact (remote work, TV, devices). Offer the remote action before asking the customer to do manual steps. Never ask for a factory reset without warning "
                  "that custom WiFi name and password will be lost. Always confirm the result and offer follow-up."),
    ]), "knowledge/kb_articles/kb_articles.json", "json")

    summary = dict(customers=len(cust), lines=len(lines_df), cdrs=len(cdr), invoices=len(inv), invoice_lines=len(lin), routers=len(routers),
                   telemetry_events=len(tel_df), care_contacts=len(cont_df), switch_requests=len(switches), ai_interactions=len(ai_int), ai_steps=len(ai_steps),
                   leak_customers=len(leak_customers), ki117_routers=len(hit), anchor=str(anchor), latest_billed_period=str(pd.Period(months[-1], "M")))
    (ROOT.parent / "generation_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
