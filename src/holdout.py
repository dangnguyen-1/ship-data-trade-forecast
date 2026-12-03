"""
Holdout (D1; roadmap 17): run once, after everything else is final.

Usage, from the repo root:
    python -m src.holdout            # runs once; writes docs/holdout_run.txt
    python -m src.holdout --force    # rerun; recorded in docs/deviations.md (reason to be filled in)

The primary model of each flow (fixed in output/models/selection.json) goes through the quarterly scheme for every
quarter from January 2025 to the last month of the model table; country-months with an official value (to the
latest published month) are scored.
Table 1 (Q1): primary vs persistence and the simple ship model; Table 2 (Q2): primary vs the IMF's estimates
(converted as in roadmap 15.1). Month-block bootstrap intervals (D11); also for the 20 largest economies.
Outputs: output/predictions/holdout_<flow>.parquet; output/tables/holdout_q1.csv, holdout_q2.csv
"""

import argparse
import json
from datetime import date, datetime

import numpy as np
import pandas as pd

import config
from src import train as TR
from src.benchmark_imf import imf_growth
from src.evaluate import month_bootstrap, scores

MARKER = config.DOCS / "holdout_run.txt"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if MARKER.exists() and not args.force:
        raise SystemExit(f"The holdout was already run ({MARKER.read_text().strip()}). D1 allows one run; "
                         "use --force only with a reason, and it will be logged.")

    rng = np.random.default_rng(config.RANDOM_SEED)
    sel = json.loads(TR.SELECTION.read_text())
    imts = pd.read_parquet(config.INTERIM / "imts_monthly.parquet")
    imts["month"] = pd.to_datetime(imts["month"])
    q1, q2, trials = [], [], []
    for flow in config.FLOWS:
        table = pd.read_parquet(config.PROCESSED / f"model_table_{flow}.parquet")
        table["month"] = pd.to_datetime(table["month"])
        features = [c for c in table.columns if c not in TR.ID_COLS]
        primary = sel[flow]["primary"]
        params = sel[flow]["tuned"][primary]["params"]
        hq = TR.quarters(config.HOLDOUT_START, table["month"].max())
        p = TR.run_scheme(table, features, primary, params, hq)
        p.to_parquet(config.OUTPUT / "predictions" / f"holdout_{flow}.parquet", index=False)
        trials.append({"date": date.today().isoformat(), "phase": "Holdout", "flow": flow,
                       "variant": f"{primary} {json.dumps(params)}", "primary": True, "period": "holdout 2025+"})
        big = set(table.groupby("ISO3")["log_trade_size"].first().nlargest(20).index)
        p = p.merge(imf_growth(flow, imts), on=["ISO3", "month"], how="left")

        ev = p.dropna(subset=["y", "pred", "persistence", "simple_ship"])
        for label, g in (("all", ev), ("20 largest economies", ev[ev["ISO3"].isin(big)])):
            y = g["y"].to_numpy()
            row = {"flow": flow, "sample": label, "primary": primary, "countries": g["ISO3"].nunique(), "n": len(g),
                   "first_month": g["month"].min().date(), "last_month": g["month"].max().date()}
            for name, col in (("model", "pred"), ("persistence", "persistence"), ("simple_ship", "simple_ship")):
                s = scores(y, g[col].to_numpy())
                row.update({f"{k}_{name}": v for k, v in s.items()})
            row["rel_MAE_vs_persistence"] = row["MAE_model"] / row["MAE_persistence"]
            row["rel_MAE_vs_simple_ship"] = row["MAE_model"] / row["MAE_simple_ship"]
            for b in ("persistence", "simple_ship"):
                d, lo, hi = month_bootstrap(g, "pred", b, rng)
                row.update({f"diff_vs_{b}": d, f"ci_lo_{b}": lo, f"ci_hi_{b}": hi})
            q1.append(row)

        ev2 = p.dropna(subset=["y", "pred", "imf_g"])
        ev2 = ev2[np.isfinite(ev2["imf_g"])]
        for label, g in (("all", ev2), ("20 largest economies", ev2[ev2["ISO3"].isin(big)])):
            y = g["y"].to_numpy()
            d, lo, hi = month_bootstrap(g, "pred", "imf_g", rng)
            q2.append({"flow": flow, "sample": label, "countries": g["ISO3"].nunique(), "n": len(g),
                       **{f"{k}_model": v for k, v in scores(y, g["pred"].to_numpy()).items()},
                       **{f"{k}_IMF": v for k, v in scores(y, g["imf_g"].to_numpy()).items()},
                       "MAE_difference": d, "ci_lo": lo, "ci_hi": hi,
                       "verdict": "model better" if hi < 0 else ("IMF better" if lo > 0 else "no clear difference")})

    a, b = pd.DataFrame(q1), pd.DataFrame(q2)
    a.round(4).to_csv(config.TABLES / "holdout_q1.csv", index=False)
    b.round(4).to_csv(config.TABLES / "holdout_q2.csv", index=False)
    log = config.DOCS / "trial_log.csv"
    old = pd.read_csv(log) if log.exists() and log.stat().st_size > 0 else pd.DataFrame()
    pd.concat([old, pd.DataFrame(trials)], ignore_index=True).to_csv(log, index=False)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    if args.force and MARKER.exists():
        with open(config.DOCS / "deviations.md", "a") as f:
            f.write(f"\n## {stamp[:10]}: holdout rerun with --force (previous: {MARKER.read_text().strip()})\n- Reason: [fill in]\n")
    MARKER.write_text(f"Holdout run {stamp}; months {a['first_month'].min()} to {a['last_month'].max()}\n")

    pd.set_option("display.width", 230)
    print(f"HOLDOUT (D1), run {stamp}\n")
    print("TABLE 1 (Q1): primary model vs baselines")
    print(a[["flow", "sample", "countries", "n", "last_month", "MAE_model", "MAE_persistence", "MAE_simple_ship",
             "rel_MAE_vs_persistence", "ci_lo_persistence", "ci_hi_persistence", "ci_hi_simple_ship"]]
          .round(3).to_string(index=False))
    print("\nTABLE 2 (Q2): primary model vs the IMF's estimates")
    print(b[["flow", "sample", "countries", "n", "MAE_model", "MAE_IMF", "MAE_difference", "ci_lo", "ci_hi", "verdict",
             "directional_accuracy_model", "directional_accuracy_IMF"]].round(3).to_string(index=False))
    print(f"\nSaved holdout_q1.csv, holdout_q2.csv; marker {MARKER}")


if __name__ == "__main__":
    main()
