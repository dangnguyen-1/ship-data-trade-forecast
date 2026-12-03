"""
Phase 11, Q4 (roadmap 16.5): what drives the models.

Usage, from the repo root (after src.train --stage test):
    python -m src.explain               # SHAP and ablations
    python -m src.explain --skip-shap   # ablations only

SHAP: the primary model of each flow, refitted (same configuration, same preprocessing) on the training rows of
the last test quarter, explained on test-period rows (a sample of up to 1,500). Figures: mean |SHAP| per feature
(top 20) and dependence plots for the top three features.
Ablations: the primary model, same configuration, run through the same quarterly test scheme without
  (a) commodity price features, (b) lagged official data, (c) ship features. Change in test MAE overall, for
  commodity exporters and for the 20 largest economies. Each ablation is recorded in the trial log (D13).
Outputs: output/tables/q4_shap_importance.csv, q4_ablations.csv; output/figures/fig4_shap_<flow>.png,
         fig5_shap_dependence_<flow>.png
"""

import argparse
import json
from datetime import date

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config
from src import train as TR

PRICE = ["oil_g", "gas_g", "coal_g", "ironore_g", "copper_g", "agri_g", "nonfuel_g", "usd_g", "gscpi",
         "oil_x_tanker", "metals_x_drybulk"]
OFFICIAL = ["y_lag3", "y_lag3to5_avg", "gap_lag3"]
SHIP = ["ton_g", "contrib_container", "contrib_drybulk", "contrib_general", "contrib_roro", "contrib_tanker", "calls_g",
        "share_tanker", "share_container", "share_drybulk", "ton_g_lag1", "ton_g_lag2", "ton_g_other_flow",
        "coverage_ratio", "gap_lag3", "oil_x_tanker", "metals_x_drybulk"]
ABLATIONS = {"without commodity prices": PRICE, "without lagged official data": OFFICIAL, "without ship features": SHIP}


def shap_values(table, features, primary, params, rng):
    import shap
    m0 = TR.quarters(config.TEST[0], config.TEST[1])[-1]
    train = table[(table["month"] <= m0 - pd.DateOffset(months=config.OFFICIAL_LAG)) & table["y"].notna()]
    test = table[(table["month"] >= pd.Timestamp(config.TEST[0])) & (table["month"] <= pd.Timestamp(config.TEST[1]))]
    test = test.sample(min(1500, len(test)), random_state=config.RANDOM_SEED)
    prep = TR.Prep(primary, features).fit(train[features], train["y"].to_numpy(float))
    model = TR.make_model(primary, params)
    model.fit(prep.transform(train[features]), prep.y(train["y"].to_numpy(float)))
    X = prep.transform(test[features])
    names = features if primary in ("hist_gbm", "xgboost") else \
        features + [f"{c}_missing" for c in prep.missing_cols]
    try:
        sv = shap.TreeExplainer(model).shap_values(X, check_additivity=False)
    except Exception as e:   # fallback: model-agnostic explainer on a background sample
        print(f"  TreeExplainer unavailable ({e.__class__.__name__}); using the permutation explainer")
        bg = X[rng.choice(len(X), min(200, len(X)), replace=False)]
        sv = shap.Explainer(model.predict, bg)(X[:500]).values
        X = X[:500]
    return np.asarray(sv), X, names


def shap_figures(flow, sv, X, names):
    imp = pd.Series(np.abs(sv).mean(axis=0), index=names).sort_values(ascending=False)
    top = imp.head(20)[::-1]
    fig, ax = plt.subplots(figsize=(8, 7))
    ax.barh(top.index, top.values, color="#3b6ea5")
    ax.set_xlabel("Mean |SHAP value| (percentage points of growth)")
    ax.set_title(f"{flow.capitalize()}: feature importance (SHAP), test period")
    fig.tight_layout()
    fig.savefig(config.FIGURES / f"fig4_shap_{flow}.png", dpi=150)
    plt.close(fig)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))
    for ax, feat in zip(axes, imp.index[:3]):
        j = names.index(feat)
        ax.scatter(X[:, j], sv[:, j], s=6, alpha=0.4)
        ax.axhline(0, color="gray", lw=0.8)
        ax.set_xlabel(feat)
        ax.set_ylabel("SHAP value")
    fig.suptitle(f"{flow.capitalize()}: SHAP dependence, top three features (preprocessed values)")
    fig.tight_layout()
    fig.savefig(config.FIGURES / f"fig5_shap_dependence_{flow}.png", dpi=150)
    plt.close(fig)
    return imp


def mae_by(p, col, mask=None):
    g = p if mask is None else p[mask]
    return float((g["y"] - g[col]).abs().mean())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-shap", action="store_true")
    args = parser.parse_args()
    rng = np.random.default_rng(config.RANDOM_SEED)
    sel = json.loads(TR.SELECTION.read_text())
    flags = pd.read_csv(config.MANUAL / "country_flags.csv").set_index("ISO3")
    commodity = set(flags.index[flags["commodity_exporter"] == 1])
    tq = TR.quarters(config.TEST[0], config.TEST[1])
    imps, abl, trials = [], [], []
    for flow in config.FLOWS:
        table = pd.read_parquet(config.PROCESSED / f"model_table_{flow}.parquet")
        features = [c for c in table.columns if c not in TR.ID_COLS]
        primary = sel[flow]["primary"]
        params = sel[flow]["tuned"][primary]["params"]
        big = set(table.groupby("ISO3")["log_trade_size"].first().nlargest(20).index)

        if not args.skip_shap:
            sv, X, names = shap_values(table, features, primary, params, rng)
            imp = shap_figures(flow, sv, X, names)
            imps.append(pd.DataFrame({"flow": flow, "feature": imp.index, "mean_abs_shap": imp.values}))
            print(f"{flow}: top SHAP features {imp.head(8).round(2).to_dict()}")

        full = pd.read_parquet(config.OUTPUT / "predictions" / f"test_{flow}.parquet")
        full = full[["ISO3", "month", "y", f"pred_{primary}"]].rename(columns={f"pred_{primary}": "full"})
        for name, drop in ABLATIONS.items():
            keep = [c for c in features if c not in drop]
            p = TR.run_scheme(table, keep, primary, params, tq)[["ISO3", "month", "pred"]]
            m = full.merge(p, on=["ISO3", "month"]).dropna(subset=["y", "full", "pred"])
            row = {"flow": flow, "ablation": name, "features_removed": len([c for c in features if c in drop])}
            for label, mask in (("all", None), ("commodity exporters", m["ISO3"].isin(commodity)),
                                ("20 largest", m["ISO3"].isin(big))):
                full_mae, abl_mae = mae_by(m, "full", mask), mae_by(m, "pred", mask)
                row[f"MAE_full_{label}"], row[f"MAE_ablated_{label}"] = full_mae, abl_mae
                row[f"change_{label}"] = abl_mae - full_mae
            abl.append(row)
            trials.append({"date": date.today().isoformat(), "phase": "Phase 11 ablation", "flow": flow,
                           "variant": f"{primary} {name}", "primary": False, "period": "test 2023-2024"})
            print(f"  {flow}: {name}: MAE {row['MAE_full_all']:.3f} -> {row['MAE_ablated_all']:.3f} "
                  f"(change {row['change_all']:+.3f}); commodity exporters {row['change_commodity exporters']:+.3f}; "
                  f"20 largest {row['change_20 largest']:+.3f}", flush=True)

    if imps:
        pd.concat(imps).round(4).to_csv(config.TABLES / "q4_shap_importance.csv", index=False)
    a = pd.DataFrame(abl)
    a.round(4).to_csv(config.TABLES / "q4_ablations.csv", index=False)
    log = config.DOCS / "trial_log.csv"
    old = pd.read_csv(log) if log.exists() and log.stat().st_size > 0 else pd.DataFrame()
    pd.concat([old, pd.DataFrame(trials)], ignore_index=True).to_csv(log, index=False)
    pd.set_option("display.width", 220)
    print("\nABLATIONS (change in test MAE when the feature group is removed; positive = the group helps)")
    print(a[["flow", "ablation", "features_removed", "change_all", "change_commodity exporters", "change_20 largest"]]
          .round(3).to_string(index=False))
    print(f"\nTrial log: {len(trials)} ablation variants added. H4: removing commodity prices should raise MAE, "
          f"most for commodity exporters.")


if __name__ == "__main__":
    main()
