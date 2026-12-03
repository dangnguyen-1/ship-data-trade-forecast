"""
Phase 11, Q3 (roadmap 16.1-16.4; D12): where ship data works and where it fails.

Usage, from the repo root (after src.evaluate):
    python -m src.heterogeneity

16.1  per country, test period: primary MAE / persistence MAE and / simple ship MAE (relative MAE; < 1 = better)
16.2  median relative MAE vs persistence for each flag group vs all other countries, with a bootstrap interval for the
      difference in medians (10,000 draws, resampling countries)
16.3  OLS of country relative MAE (vs persistence) on the six flags, log trade size and tons per dollar, with HC1
      robust standard errors; H3 supported if hub, air-freight, pipeline, SIDS and land-border coefficients are positive
16.4  world map of relative MAE vs persistence (requires geopandas; skipped otherwise)
Outputs: output/tables/q3_country_accuracy.csv, q3_groups.csv, q3_regression.csv; output/figures/fig3_world_map_<flow>.png
"""

from math import erf, sqrt

import numpy as np
import pandas as pd

import config

FLAGS = ["transshipment_hub", "airfreight_exporter", "pipeline_exporter", "sids", "land_border_trader",
         "commodity_exporter"]
H3_FLAGS = FLAGS[:5]
MAP_URL = "https://naciscdn.org/naturalearth/110m/cultural/ne_110m_admin_0_countries.zip"


def country_accuracy(flow):
    p = pd.read_parquet(config.OUTPUT / "predictions" / f"test_{flow}.parquet")
    primary = p["primary"].iloc[0]
    p = p.dropna(subset=["y", f"pred_{primary}", "persistence", "simple_ship"])
    ae = lambda c: (p["y"] - p[c]).abs()
    d = pd.DataFrame({"ISO3": p["ISO3"], "m": ae(f"pred_{primary}"), "pe": ae("persistence"), "ss": ae("simple_ship")})
    c = d.groupby("ISO3").mean()
    c["rel_vs_persistence"] = c["m"] / c["pe"]
    c["rel_vs_simple_ship"] = c["m"] / c["ss"]
    c = c.rename(columns={"m": "MAE_primary", "pe": "MAE_persistence", "ss": "MAE_simple_ship"})
    c["flow"] = flow
    return c.reset_index(), primary


def grouped(c, flags, rng):
    rows = []
    for f in FLAGS:
        inside = c.loc[c["ISO3"].isin(flags.index[flags[f] == 1]), "rel_vs_persistence"].to_numpy()
        outside = c.loc[~c["ISO3"].isin(flags.index[flags[f] == 1]), "rel_vs_persistence"].to_numpy()
        if len(inside) < 2:
            continue
        bi = np.median(inside[rng.integers(0, len(inside), (config.BOOTSTRAP_RUNS, len(inside)))], axis=1)
        bo = np.median(outside[rng.integers(0, len(outside), (config.BOOTSTRAP_RUNS, len(outside)))], axis=1)
        lo, hi = np.percentile(bi - bo, [2.5, 97.5])
        rows.append({"flag": f, "countries": len(inside), "median_rel_MAE_group": np.median(inside),
                     "median_rel_MAE_others": np.median(outside), "difference": np.median(inside) - np.median(outside),
                     "ci_lo": lo, "ci_hi": hi})
    return pd.DataFrame(rows)


def ols_hc1(y, X, names):
    X = np.column_stack([np.ones(len(y)), X])
    n, k = X.shape
    xtx_inv = np.linalg.inv(X.T @ X)
    beta = xtx_inv @ X.T @ y
    e = y - X @ beta
    meat = X.T @ (X * (e ** 2)[:, None])
    cov = xtx_inv @ meat @ xtx_inv * n / (n - k)
    se = np.sqrt(np.diag(cov))
    t = beta / se
    p = [2 * (1 - 0.5 * (1 + erf(abs(v) / sqrt(2)))) for v in t]
    r2 = 1 - (e @ e) / ((y - y.mean()) @ (y - y.mean()))
    return pd.DataFrame({"term": ["intercept"] + names, "coef": beta, "se_HC1": se, "t": t, "p": p}), r2, n


def world_map(c, flow):
    try:
        import geopandas as gpd
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("  (geopandas not installed: world map skipped; pip install geopandas to draw it)")
        return
    world = gpd.read_file(MAP_URL)
    iso = "ADM0_A3" if "ADM0_A3" in world.columns else "ISO_A3"
    w = world.merge(c[["ISO3", "rel_vs_persistence"]], left_on=iso, right_on="ISO3", how="left")
    fig, ax = plt.subplots(figsize=(13, 6.5))
    w.plot(ax=ax, color="#dddddd", edgecolor="white", linewidth=0.3)
    w.dropna(subset=["rel_vs_persistence"]).plot(
        ax=ax, column="rel_vs_persistence", cmap="RdBu_r", vmin=0.5, vmax=1.5, legend=True, edgecolor="white", linewidth=0.3,
        legend_kwds={"label": "Relative MAE vs persistence (< 1: ship-data model better)", "shrink": 0.6})
    ax.set_title(f"{flow.capitalize()}: where the ship-data model beats persistence, 2023-2024 (gray: not in sample)")
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(config.FIGURES / f"fig3_world_map_{flow}.png", dpi=150)
    plt.close(fig)


def main():
    rng = np.random.default_rng(config.RANDOM_SEED)
    flags = pd.read_csv(config.MANUAL / "country_flags.csv").set_index("ISO3")
    all_c, groups, regs = [], [], []
    for flow in config.FLOWS:
        c, primary = country_accuracy(flow)
        all_c.append(c)
        g = grouped(c, flags, rng)
        g.insert(0, "flow", flow)
        groups.append(g)
        tbl = pd.read_parquet(config.PROCESSED / f"model_table_{flow}.parquet").groupby("ISO3")[
            ["log_trade_size", "tons_per_dollar"]].first()
        d = c.set_index("ISO3").join(flags[FLAGS]).join(tbl).dropna(subset=FLAGS + ["log_trade_size", "tons_per_dollar"])
        names = FLAGS + ["log_trade_size", "tons_per_dollar"]
        r, r2, n = ols_hc1(d["rel_vs_persistence"].to_numpy(float), d[names].to_numpy(float), names)
        r.insert(0, "flow", flow)
        r["R2"], r["n_countries"] = r2, n
        regs.append(r)
        config.FIGURES.mkdir(parents=True, exist_ok=True)
        world_map(c, flow)

    c, g, r = pd.concat(all_c), pd.concat(groups), pd.concat(regs)
    c.round(4).to_csv(config.TABLES / "q3_country_accuracy.csv", index=False)
    g.round(4).to_csv(config.TABLES / "q3_groups.csv", index=False)
    r.round(4).to_csv(config.TABLES / "q3_regression.csv", index=False)

    pd.set_option("display.width", 200)
    print("Q3: COUNTRY-LEVEL ACCURACY, test period (relative MAE: primary / persistence; < 1 = model better)\n")
    for flow in config.FLOWS:
        x = c[c["flow"] == flow]
        print(f"{flow}: model beats persistence in {(x['rel_vs_persistence'] < 1).sum()} of {len(x)} countries; "
              f"median relative MAE {x['rel_vs_persistence'].median():.3f}")
        print("  best 5: ", x.nsmallest(5, "rel_vs_persistence")[["ISO3", "rel_vs_persistence"]].round(2).values.tolist())
        print("  worst 5:", x.nlargest(5, "rel_vs_persistence")[["ISO3", "rel_vs_persistence"]].round(2).values.tolist())
    print("\nGROUPED (median relative MAE vs persistence; difference = group - others, bootstrap over countries)")
    print(g.round(3).to_string(index=False))
    print("\nREGRESSION (HC1 robust standard errors); H3 predicts positive coefficients for the first five flags")
    print(r.round(3).to_string(index=False))
    for flow in config.FLOWS:
        x = r[(r["flow"] == flow) & r["term"].isin(H3_FLAGS)]
        print(f"  {flow}: positive H3 coefficients {int((x['coef'] > 0).sum())} of 5; "
              f"positive and significant at 5%: {int(((x['coef'] > 0) & (x['p'] < 0.05)).sum())} of 5")


if __name__ == "__main__":
    main()
