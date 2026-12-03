"""
Unit tests for the training scheme (roadmap 11.9, D8). Run from the repo root:  pytest -q

1. Winsorizing, filling and scaling parameters come from training rows only: changing rows that are not in the
   training set (targets and features after month m0 - 3) changes no prediction for the quarter starting at m0.
2. The training set for a quarter starting at m0 contains only target months up to m0 - 3.
"""

import numpy as np
import pandas as pd

from src import train as TR


def panel(seed=0):
    rng = np.random.default_rng(seed)
    months = pd.date_range("2020-01-01", "2022-12-01", freq="MS")
    rows = []
    for iso in [f"C{i}" for i in range(20)]:
        for m in months:
            ton = rng.normal(0, 10)
            rows.append({"ISO3": iso, "month": m, "flow": "exports", "nowcast_date": m, "ton_g": ton,
                         "contrib_container": rng.normal(0, 3), "share_tanker": rng.uniform(0, 1),
                         "y": 0.6 * ton + rng.normal(0, 3)})
    t = pd.DataFrame(rows)
    t["y_lag3"] = t.groupby("ISO3")["y"].shift(3)
    return t


FEATURES = ["ton_g", "contrib_container", "share_tanker", "y_lag3"]
M0 = pd.Timestamp("2022-04-01")


def predictions(t, model_type="ridge", params=None):
    p = TR.run_scheme(t, FEATURES, model_type, params or {"alpha": 1.0}, [M0])
    return p.sort_values(["ISO3", "month"])["pred"].to_numpy()


def test_preprocessing_uses_training_rows_only():
    t = panel()
    base = predictions(t)
    changed = t.copy()
    later = changed["month"] > M0 - pd.DateOffset(months=3)
    changed.loc[later & (changed["month"] < M0), "y"] *= 50              # targets not yet known at m0
    changed.loc[changed["month"] > M0 + pd.DateOffset(months=2), FEATURES] *= 50   # rows after the quarter
    assert np.allclose(base, predictions(changed))


def test_training_rows_end_at_m0_minus_3():
    t = panel()
    cutoff = M0 - pd.DateOffset(months=3)
    with_extreme = t.copy()
    with_extreme.loc[with_extreme["month"] == cutoff, "y"] = 1e6          # inside the training set
    assert not np.allclose(predictions(t), predictions(with_extreme))   # so it must matter


def test_winsor_cutoffs_come_from_training_data():
    t = panel()
    train = t[t["month"] <= M0 - pd.DateOffset(months=3)].dropna(subset=["y"])
    prep = TR.Prep("ridge", FEATURES).fit(train[FEATURES], train["y"].to_numpy())
    assert np.isclose(prep.hi["ton_g"], train["ton_g"].quantile(0.99))
    assert np.isclose(prep.y_hi, np.nanquantile(train["y"], 0.99))
