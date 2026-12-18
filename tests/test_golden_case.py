"""The synthetic data encodes the business story exactly (so evaluation has a ground truth)."""
import glob
from pathlib import Path

import pandas as pd
import pytest

LANDING = Path(__file__).resolve().parent.parent / "out" / "landing"
pytestmark = pytest.mark.skipif(not LANDING.exists(), reason="run data_gen/generate.py first")


def test_golden_bill_difference_is_cpi_plus_wrong_charge():
    h = pd.concat(pd.read_parquet(f) for f in glob.glob(str(LANDING / "billing/invoices/headers/*.parquet")))
    g = h[h.customer_id == "CUST-004217"].sort_values("billing_period").tail(2)
    prev, latest = g.iloc[0], g.iloc[1]
    assert round(latest.total_eur - prev.total_eur, 2) == 2.53
    assert round((latest.connectivity_eur - prev.connectivity_eur) + (latest.tv_eur - prev.tv_eur), 2) == 1.98
    assert latest.usage_eur == 0.55


def test_golden_wrong_cdr_uses_legacy_code():
    c = pd.concat(pd.read_json(f, lines=True) for f in glob.glob(str(LANDING / "billing/cdrs/*.json")))
    g = c[(c.customer_id == "CUST-004217") & (c.charge_eur_ex_vat > 0)]
    assert list(g.rating_code) == ["NFX_LEGACY_OOB"] and g.charge_eur_ex_vat.iloc[0] == 0.45


def test_dirty_rows_exist_for_expectations():
    c = pd.concat(pd.read_json(f, lines=True) for f in glob.glob(str(LANDING / "billing/cdrs/*.json")))
    assert (c.duration_s < 0).sum() == 25


def test_every_customer_has_a_unique_valid_dni_and_alex_is_the_golden_one():
    c = pd.concat(pd.read_csv(f, dtype=str) for f in glob.glob(str(LANDING / "crm/customers/customers_full_*.csv")))
    assert c.national_id.is_unique
    assert all("TRWAGMYFPDXBNJZSQVHLCKE"[int(d[:8]) % 23] == d[8] for d in c.national_id)
    assert c.loc[c.customer_id == "CUST-004217", "national_id"].item() == "71234217C"
