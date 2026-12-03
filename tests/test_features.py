"""
Unit tests for the feature construction (roadmap 11.9). Run from the repo root:  pytest -q

1. Growth and contribution formulas match the worked examples (Appendix D.1, D.2).
2. No feature for month m uses official data later than m - 3 (D3): changing official data for months m - 2,
   m - 1 and m changes the target for month m but no feature.
3. No feature for month m uses ship data after month m.
4. The sample rule (D5) excludes countries with too little official data or too few port calls.
"""

import numpy as np
import pandas as pd

from src import build_features as B

TYPES = B.TYPES
COUNTRIES = ["AAA", "BBB"]
MONTHS = pd.date_range("2018-01-01", "2024-12-01", freq="MS")
TARGET = pd.Timestamp("2022-06-01")


def synthetic():
    rng = np.random.default_rng(0)
    rows = []
    for iso in COUNTRIES:
        for m in MONTHS[12:]:   # PortWatch from 2019
            r = {"ISO3": iso, "month": m, "active_ports": 5, "days_observed": m.days_in_month}
            for f in ("import", "export"):
                for t in TYPES:
                    r[f"{f}_{t}"] = rng.uniform(100, 200)
                r[f] = sum(r[f"{f}_{t}"] for t in TYPES)
            r["portcalls"] = 300
            rows.append(r)
    cm = pd.DataFrame(rows)
    imts = pd.DataFrame([{"ISO3": iso, "flow": fl, "month": m, "value_usd": rng.uniform(1e9, 2e9)}
                         for iso in COUNTRIES for fl in ("exports", "imports") for m in MONTHS])
    sup = pd.DataFrame({"month": MONTHS, **{c: rng.uniform(50, 150, len(MONTHS)) for c in B.COMMODITIES},
                        "usd_broad": rng.uniform(100, 120, len(MONTHS)), "gscpi": rng.normal(0, 1, len(MONTHS)),
                        "lny_month": [int(m.month == 2) for m in MONTHS]})
    meta = pd.DataFrame({"ISO3": COUNTRIES, "region": ["East Asia & Pacific", "Europe & Central Asia"],
                         "income": ["High income", "Upper middle income"]})
    return cm, imts, sup, meta


def table(cm, imts, sup, meta):
    return B.build_table("exports", cm, imts, sup, meta, COUNTRIES, MONTHS[-1]).set_index(["ISO3", "month"])


def feature_cols(t):
    return [c for c in t.columns if c not in ("y", "flow", "nowcast_date")]


def test_log_growth_matches_worked_example():
    assert abs(B.log_growth(62.5, 58.0) - 7.47) < 0.005


def test_contribution_matches_worked_example():
    assert abs(B.contribution(4.4, 4.0, 10.0) - 4.0) < 1e-9


def test_no_feature_uses_official_data_after_m_minus_3():
    cm, imts, sup, meta = synthetic()
    base = table(cm, imts, sup, meta)
    changed = imts.copy()
    hit = (changed["ISO3"] == "AAA") & (changed["flow"] == "exports") & \
          changed["month"].isin([TARGET - pd.DateOffset(months=k) for k in (0, 1, 2)])
    changed.loc[hit, "value_usd"] *= 1.5
    new = table(cm, changed, sup, meta)
    cols = feature_cols(base)
    pd.testing.assert_series_equal(base.loc[("AAA", TARGET), cols], new.loc[("AAA", TARGET), cols])
    assert base.loc[("AAA", TARGET), "y"] != new.loc[("AAA", TARGET), "y"]            # the target does change
    later = TARGET + pd.DateOffset(months=3)
    assert base.loc[("AAA", later), "y_lag3"] != new.loc[("AAA", later), "y_lag3"]    # and so does m + 3's lag


def test_no_feature_uses_ship_data_after_month_m():
    cm, imts, sup, meta = synthetic()
    base = table(cm, imts, sup, meta)
    changed = cm.copy()
    after = (changed["ISO3"] == "AAA") & (changed["month"] > TARGET)
    changed.loc[after, ["export", "import", "portcalls"] + [f"export_{t}" for t in TYPES]] *= 3
    new = table(changed, imts, sup, meta)
    cols = feature_cols(base)
    pd.testing.assert_series_equal(base.loc[("AAA", TARGET), cols], new.loc[("AAA", TARGET), cols])


def test_sample_rule_excludes_thin_data_and_few_port_calls():
    cm, imts, sup, meta = synthetic()
    cm = pd.concat([cm, cm[cm["ISO3"] == "BBB"].assign(ISO3="CCC", portcalls=10)])
    imts = pd.concat([imts, imts[imts["ISO3"] == "BBB"].assign(ISO3="CCC"),
                      imts[(imts["ISO3"] == "BBB") & (imts["month"] < "2020-01-01")].assign(ISO3="DDD")])
    cm = pd.concat([cm, cm[cm["ISO3"] == "BBB"].assign(ISO3="DDD")])
    s = B.select_sample(cm, imts).set_index("ISO3")
    assert bool(s.loc["AAA", "included"]) and bool(s.loc["BBB", "included"])
    assert "port calls" in s.loc["CCC", "reason"]
    assert "official data below" in s.loc["DDD", "reason"]
