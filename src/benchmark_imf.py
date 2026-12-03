"""
Phase 10 (roadmap 15): Q2, the primary model vs the IMF's own estimates (PortWatch Monthly_TradeNow).

Usage, from the repo root (after src.evaluate):
    python -m src.benchmark_imf

Conversion (15.1): the IMF value index (2024 = 100) is put in US dollars by scaling it so that its 2024 average equals
the official 2024 average for the country and flow; growth = 100 x ln(IMF estimate, month m / official value, m - 12).
Alternative reported alongside: growth of the IMF index itself, 100 x ln(index m / index m - 12).
Comparison (15.2): MAE, RMSE, directional accuracy on the same country-months (test period), and the MAE difference
(primary - IMF) with a month-block bootstrap interval (10,000 draws, D11). Also for the 20 largest economies.
Outputs: output/tables/q2_imf_benchmark.csv, q2_imf_differences.csv
"""

import glob

import numpy as np
import pandas as pd

import config
from src.evaluate import month_bootstrap, scores

INDEX = {"exports": "value_export_total", "imports": "value_import_total"}


def imf_growth(flow, imts):
    files = sorted(glob.glob(str(config.RAW_IMF_NOWCAST / "monthly_tradenow_2*.csv")))
    tn = pd.read_csv(files[-1])
    tn = tn[tn["ISO3"].astype(str).str.isalpha()].copy()   # countries (IMF groups have numeric codes)
    tn["month"] = pd.to_datetime(tn["date"].astype(str).str[:10])
    tn = tn[["ISO3", "month", INDEX[flow]]].rename(columns={INDEX[flow]: "index"})
    off = imts[imts["flow"] == flow][["ISO3", "month", "value_usd"]]
    base = off[off["month"].dt.year == 2024].groupby("ISO3")["value_usd"].mean()
    tn["imf_usd"] = tn["index"] / 100 * tn["ISO3"].map(base)
    lag = off.assign(month=off["month"] + pd.DateOffset(months=12)).rename(columns={"value_usd": "official_m12"})
    tn = tn.merge(lag, on=["ISO3", "month"], how="left")
    with np.errstate(divide="ignore", invalid="ignore"):
        tn["imf_g"] = 100 * np.log(tn["imf_usd"] / tn["official_m12"])
        idx12 = tn.sort_values("month").groupby("ISO3")["index"].shift(12)
        tn["imf_g_index"] = 100 * np.log(tn["index"] / idx12.reindex(tn.index))
    return tn[["ISO3", "month", "imf_g", "imf_g_index"]]


def main():
    rng = np.random.default_rng(config.RANDOM_SEED)
    imts = pd.read_parquet(config.INTERIM / "imts_monthly.parquet")
    imts["month"] = pd.to_datetime(imts["month"])
    rows, diffs = [], []
    for flow in config.FLOWS:
        p = pd.read_parquet(config.OUTPUT / "predictions" / f"test_{flow}.parquet")
        p["month"] = pd.to_datetime(p["month"])
        primary = p["primary"].iloc[0]
        pc = f"pred_{primary}"
        tbl = pd.read_parquet(config.PROCESSED / f"model_table_{flow}.parquet")
        big = set(tbl.groupby("ISO3")["log_trade_size"].first().nlargest(20).index)
        m = p.merge(imf_growth(flow, imts), on=["ISO3", "month"], how="inner").dropna(subset=["y", pc, "imf_g", "imf_g_index"])
        m = m[np.isfinite(m["imf_g"]) & np.isfinite(m["imf_g_index"])]
        if m.empty:
            raise SystemExit(f"{flow}: no country-months where both the model and the IMF have a value; check the IMF file.")
        for label, g in (("all overlapping", m), ("20 largest economies", m[m["ISO3"].isin(big)])):
            y = g["y"].to_numpy()
            for method, col in ((f"primary ({primary})", pc), ("IMF estimate (rebased, 15.1)", "imf_g"),
                                ("IMF estimate (index growth)", "imf_g_index"), ("persistence", "persistence")):
                rows.append({"flow": flow, "sample": label, "method": method, "countries": g["ISO3"].nunique(),
                             "n": len(g), **scores(y, g[col].to_numpy())})
            for comp in ("imf_g", "imf_g_index"):
                d, lo, hi = month_bootstrap(g, pc, comp, rng)
                diffs.append({"flow": flow, "sample": label, "comparison": f"primary - {comp}", "MAE_difference": d,
                              "ci_lo": lo, "ci_hi": hi,
                              "verdict": "model better" if hi < 0 else ("IMF better" if lo > 0 else "no clear difference")})
    r, dfr = pd.DataFrame(rows), pd.DataFrame(diffs)
    r.round(4).to_csv(config.TABLES / "q2_imf_benchmark.csv", index=False)
    dfr.round(4).to_csv(config.TABLES / "q2_imf_differences.csv", index=False)
    pd.set_option("display.width", 200)
    print("Q2: PRIMARY MODEL vs THE IMF'S ESTIMATES, test period 2023-2024, same country-months\n")
    print(r.round(3).to_string(index=False))
    print("\nMAE difference (primary - IMF), 95% month-block bootstrap interval:")
    print(dfr.round(3).to_string(index=False))
    print("\nFairness notes (roadmap 15.3): the IMF series (Monthly_TradeNow) is the current version, probably revised with "
          "hindsight rather than as published at the time; its method is country-specific and may use other inputs; "
          "its estimates can be produced within about 7 working days of month end, while this project's nowcast date "
          "is the 15th of the following month.")


if __name__ == "__main__":
    main()
