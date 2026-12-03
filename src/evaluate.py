"""
Phase 9 (roadmap 14; D11): Q1, out-of-sample accuracy on the test period (2023-2024).

Usage, from the repo root (after `python -m src.train --stage test`):
    python -m src.evaluate

Every method is evaluated on the same country-months: those with an official value and a prediction from every
model and both baselines.
Table (14.1): MAE, RMSE, directional accuracy (rows with zero actual growth excluded), relative MAE vs persistence
and vs the simple ship model.
H1 (14.2): primary model MAE minus each baseline's MAE, 95% interval from a month-block bootstrap (10,000 draws of
whole months, D11, Appendix D.6); supported if both intervals lie below zero.
Breakdowns (14.3): MAE by month, by region and income group, and for the 20 largest economies vs the rest.
Outputs: output/tables/q1_accuracy.csv, q1_h1_tests.csv, q1_by_month.csv, q1_by_group.csv;
         output/figures/fig1_mae_by_month.png
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config

MODELS = ["ridge", "random_forest", "hist_gbm", "xgboost"]
BASELINES = ["persistence", "simple_ship"]


def load(flow):
    p = pd.read_parquet(config.OUTPUT / "predictions" / f"test_{flow}.parquet")
    cols = [f"pred_{m}" for m in MODELS] + BASELINES
    p = p.dropna(subset=["y"] + cols).copy()
    p["month"] = pd.to_datetime(p["month"])
    return p, p["primary"].iloc[0]


def scores(y, pred):
    err = pred - y
    nz = y != 0
    return {"MAE": float(np.mean(np.abs(err))), "RMSE": float(np.sqrt(np.mean(err ** 2))),
            "directional_accuracy": float(np.mean(np.sign(pred[nz]) == np.sign(y[nz])))}


def accuracy_table(p, flow, primary):
    y = p["y"].to_numpy()
    methods = {m: p[f"pred_{m}"].to_numpy() for m in MODELS}
    methods.update({b: p[b].to_numpy() for b in BASELINES})
    rows = [{"flow": flow, "method": k, "primary": k == primary, "n": len(p), **scores(y, v)} for k, v in methods.items()]
    t = pd.DataFrame(rows)
    pers, ship = t.loc[t["method"] == "persistence", "MAE"].item(), t.loc[t["method"] == "simple_ship", "MAE"].item()
    t["rel_MAE_vs_persistence"] = t["MAE"] / pers
    t["rel_MAE_vs_simple_ship"] = t["MAE"] / ship
    return t


def month_bootstrap(p, a, b, rng):
    """95% interval for MAE(a) - MAE(b), resampling whole months (Appendix D.6)."""
    ae_a, ae_b = (p["y"] - p[a]).abs().to_numpy(), (p["y"] - p[b]).abs().to_numpy()
    codes, months = pd.factorize(p["month"])
    sa = np.bincount(codes, weights=ae_a)
    sb = np.bincount(codes, weights=ae_b)
    n = np.bincount(codes)
    draws = rng.integers(0, len(months), (config.BOOTSTRAP_RUNS, len(months)))
    diff = sa[draws].sum(1) / n[draws].sum(1) - sb[draws].sum(1) / n[draws].sum(1)
    return float(ae_a.mean() - ae_b.mean()), *np.percentile(diff, [2.5, 97.5])


def group_of(p):
    reg = [c for c in p.columns if c.startswith("region_")]
    inc = [c for c in p.columns if c.startswith("income_")]
    return reg, inc


def main():
    rng = np.random.default_rng(config.RANDOM_SEED)
    tables, tests, by_month, by_group = [], [], [], []
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5), sharey=False)
    for ax, flow in zip(axes, config.FLOWS):
        p, primary = load(flow)
        t = accuracy_table(p, flow, primary)
        tables.append(t)
        pc = f"pred_{primary}"
        for b in BASELINES:
            d, lo, hi = month_bootstrap(p, pc, b, rng)
            tests.append({"flow": flow, "primary": primary, "baseline": b, "MAE_difference": d, "ci_lo": lo, "ci_hi": hi,
                          "interval_below_zero": hi < 0})

        p["ae_primary"] = (p["y"] - p[pc]).abs()
        p["ae_persistence"] = (p["y"] - p["persistence"]).abs()
        p["ae_simple_ship"] = (p["y"] - p["simple_ship"]).abs()
        m = p.groupby("month")[["ae_primary", "ae_persistence", "ae_simple_ship"]].mean().reset_index()
        m.insert(0, "flow", flow)
        by_month.append(m)
        ax.plot(m["month"], m["ae_primary"], label=f"primary ({primary})", lw=2)
        ax.plot(m["month"], m["ae_persistence"], label="persistence", ls="--")
        ax.plot(m["month"], m["ae_simple_ship"], label="simple ship model", ls=":")
        ax.set_title(f"{flow.capitalize()}: MAE by month, test period")
        ax.set_ylabel("MAE (percentage points)")
        ax.legend(fontsize=8)

        tbl = pd.read_parquet(config.PROCESSED / f"model_table_{flow}.parquet")
        size = tbl.groupby("ISO3")["log_trade_size"].first()
        big = set(size.nlargest(20).index)
        meta = tbl.groupby("ISO3").first()
        reg, inc = group_of(meta)
        groups = {"20 largest economies": p["ISO3"].isin(big), "other economies": ~p["ISO3"].isin(big)}
        for col in reg + inc:
            members = set(meta.index[meta[col] == 1])
            groups[col.replace("region_", "region: ").replace("income_", "income: ")] = p["ISO3"].isin(members)
        for name, mask in groups.items():
            g = p[mask]
            if len(g):
                by_group.append({"flow": flow, "group": name, "countries": g["ISO3"].nunique(), "n": len(g),
                                 "MAE_primary": g["ae_primary"].mean(), "MAE_persistence": g["ae_persistence"].mean(),
                                 "MAE_simple_ship": g["ae_simple_ship"].mean(),
                                 "rel_MAE_vs_persistence": g["ae_primary"].mean() / g["ae_persistence"].mean()})

    fig.tight_layout()
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(config.FIGURES / "fig1_mae_by_month.png", dpi=150)
    acc, h1 = pd.concat(tables), pd.DataFrame(tests)
    config.TABLES.mkdir(parents=True, exist_ok=True)
    acc.round(4).to_csv(config.TABLES / "q1_accuracy.csv", index=False)
    h1.round(4).to_csv(config.TABLES / "q1_h1_tests.csv", index=False)
    pd.concat(by_month).round(4).to_csv(config.TABLES / "q1_by_month.csv", index=False)
    grp = pd.DataFrame(by_group)
    grp.round(4).to_csv(config.TABLES / "q1_by_group.csv", index=False)

    pd.set_option("display.width", 200)
    print("Q1: TEST PERIOD 2023-2024 (MAE in percentage points of year-over-year growth)\n")
    print(acc.round(3).to_string(index=False))
    print("\nH1: primary model MAE minus baseline MAE (95% month-block bootstrap interval)")
    print(h1.round(3).to_string(index=False))
    for flow in config.FLOWS:
        ok = h1[h1["flow"] == flow]["interval_below_zero"].all()
        print(f"  {flow}: H1 {'SUPPORTED' if ok else 'NOT supported'} (both intervals below zero required)")
    print("\nBy group (selected):")
    print(grp[grp["group"].isin(["20 largest economies", "other economies"])].round(2).to_string(index=False))
    print(f"\nSaved q1_accuracy.csv, q1_h1_tests.csv, q1_by_month.csv, q1_by_group.csv, fig1_mae_by_month.png")


if __name__ == "__main__":
    main()
